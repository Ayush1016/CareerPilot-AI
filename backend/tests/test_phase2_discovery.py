import asyncio
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.db.database import Base
from app.db.models import CompanyBoard, DiscoveredJob, JobSourceAttribution, SchedulerState
from app.main import app
from app.services.intelligence.scheduler_service import (
    JobSchedulerManager,
    _get_lock,
    mark_expired_jobs,
    run_ingestion_cycle,
)
from app.services.intelligence.source_adapters import (
    SourceAdapterError,
    fetch_ashby_jobs,
    fetch_jooble_jobs,
    record_source_health,
    request_json_with_retry,
)
from app.services.job_hunter.job_deduplication_service import JobDeduplicationService
from app.services.job_hunter.job_source_service import JobSourceService


def _make_memory_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def _mock_response(status_code: int, json_body=None, text_body: str = "", headers=None):
    req = httpx.Request("GET", "https://example.test/api")
    if json_body is not None:
        return httpx.Response(status_code, json=json_body, headers=headers or {}, request=req)
    return httpx.Response(status_code, text=text_body, headers=headers or {}, request=req)


def test_request_retry_classifies_401_and_403_as_access_denied():
    async def _run():
        async with httpx.AsyncClient() as client:
            with patch.object(client, "request", new=AsyncMock(return_value=_mock_response(401))):
                with pytest.raises(SourceAdapterError) as exc:
                    await request_json_with_retry(client, "GET", "https://example.test", max_retries=2)
                assert exc.value.status == "access_denied"

            with patch.object(client, "request", new=AsyncMock(return_value=_mock_response(403))):
                with pytest.raises(SourceAdapterError) as exc:
                    await request_json_with_retry(client, "GET", "https://example.test", max_retries=2)
                assert exc.value.status == "access_denied"

    asyncio.run(_run())


def test_request_retry_classifies_429_rate_limit_with_retry_after():
    async def _run():
        async with httpx.AsyncClient() as client:
            resp = _mock_response(429, headers={"Retry-After": "120"})
            with patch.object(client, "request", new=AsyncMock(return_value=resp)):
                with pytest.raises(SourceAdapterError) as exc:
                    await request_json_with_retry(client, "GET", "https://example.test", max_retries=1)
                assert exc.value.status == "rate_limited"
                assert exc.value.rate_limit_status == "rate_limited"
                assert exc.value.retry_after_seconds == 120.0

    asyncio.run(_run())


def test_request_retry_recovers_from_transient_503_and_catches_malformed_json():
    async def _run():
        async with httpx.AsyncClient() as client:
            mock_req = AsyncMock(
                side_effect=[
                    _mock_response(503),
                    _mock_response(200, json_body={"ok": True}),
                ]
            )
            with patch.object(client, "request", new=mock_req):
                data, reqs = await request_json_with_retry(
                    client, "GET", "https://example.test", max_retries=2, backoff_base=0.01
                )
                assert data == {"ok": True}
                assert reqs == 2

            with patch.object(
                client, "request", new=AsyncMock(return_value=_mock_response(200, text_body="{not json"))
            ):
                with pytest.raises(SourceAdapterError) as exc:
                    await request_json_with_retry(client, "GET", "https://example.test", max_retries=0)
                assert "Malformed JSON" in str(exc.value)

    asyncio.run(_run())


def test_jooble_missing_credentials_and_pagination():
    async def _run():
        async with httpx.AsyncClient() as client:
            with pytest.raises(SourceAdapterError) as exc:
                await fetch_jooble_jobs(client, "", "Python", "India", limit=15)
            assert exc.value.status == "missing_credentials"

            page1 = {
                "jobs": [
                    {
                        "id": f"p1-{i}",
                        "title": "Python Backend Engineer",
                        "company": f"Co {i}",
                        "location": "Bengaluru, India",
                        "snippet": "FastAPI Python SQL",
                        "link": f"https://example.com/j/p1-{i}",
                    }
                    for i in range(10)
                ]
                + [
                    {
                        "id": "writer-1",
                        "title": "Freelance Content Writer",
                        "company": "BlogCo",
                        "location": "India",
                        "snippet": "Write articles",
                        "link": "https://example.com/j/writer-1",
                    }
                ]
            }
            page2 = {
                "jobs": [
                    {
                        "id": "p2-1",
                        "title": "AI Engineer",
                        "company": "AICo",
                        "location": "Hyderabad, India",
                        "snippet": "LLMs and Python",
                        "link": "https://example.com/j/p2-1",
                    }
                ]
            }
            mock_req = AsyncMock(
                side_effect=[
                    _mock_response(200, json_body=page1),
                    _mock_response(200, json_body=page2),
                ]
            )
            with patch.object(client, "request", new=mock_req):
                jobs, reqs = await fetch_jooble_jobs(
                    client, "fake-key", "Python", "India", limit=15, max_pages=2
                )
                assert reqs == 2
                assert len(jobs) == 11
                assert all("writer" not in j["title"].lower() for j in jobs)

    asyncio.run(_run())


def test_ashby_india_filter_and_404_isolation():
    async def _run():
        async with httpx.AsyncClient() as client:
            payload = {
                "jobs": [
                    {
                        "id": "1",
                        "title": "Senior Backend Engineer",
                        "location": "Bengaluru, India",
                        "isRemote": False,
                        "jobUrl": "https://jobs.ashbyhq.com/ok/1",
                        "descriptionPlain": "Python FastAPI",
                        "publishedAt": "2026-12-20T00:00:00Z",
                    },
                    {
                        "id": "2",
                        "title": "Backend Engineer",
                        "location": "San Francisco, USA",
                        "isRemote": False,
                        "jobUrl": "https://jobs.ashbyhq.com/ok/2",
                        "descriptionPlain": "Python",
                    },
                ]
            }
            mock_req = AsyncMock(
                side_effect=[
                    _mock_response(404),
                    _mock_response(200, json_body=payload),
                ]
            )
            with patch.object(client, "request", new=mock_req):
                jobs, reqs = await fetch_ashby_jobs(
                    client,
                    boards=["missing-board", "active-board"],
                    keywords_lower={"python", "backend"},
                    mode="india",
                    country="India",
                    city="All India",
                    limit=10,
                )
                assert reqs == 2
                assert len(jobs) == 1
                assert jobs[0]["location"] == "Bengaluru, India"

    asyncio.run(_run())


def test_adzuna_pagination_and_currency_normalization():
    async def _run():
        svc = JobSourceService()
        settings = Settings(adzuna_app_id="id", adzuna_api_key="key")
        async with httpx.AsyncClient() as client:
            p1 = {
                "results": [
                    {
                        "id": "a1",
                        "title": "Python Engineer",
                        "company": {"display_name": "Acme IN"},
                        "location": {"display_name": "Bangalore"},
                        "salary_min": 1200000,
                        "salary_max": 2000000,
                        "description": "Python FastAPI",
                        "redirect_url": "https://adzuna.in/a1",
                        "created": "2026-12-22T00:00:00Z",
                    }
                ]
            }
            with patch.object(client, "request", new=AsyncMock(return_value=_mock_response(200, json_body=p1))):
                in_jobs, reqs = await svc._fetch_adzuna(client, settings, "in", "Python", None, limit=5)
                assert reqs == 1
                assert in_jobs[0]["salary_currency"] == "INR"

            with patch.object(client, "request", new=AsyncMock(return_value=_mock_response(200, json_body=p1))):
                gb_jobs, _ = await svc._fetch_adzuna(client, settings, "gb", "Python", None, limit=5)
                assert gb_jobs[0]["salary_currency"] == "GBP"

    asyncio.run(_run())


def test_multi_source_deduplication_and_content_hash_updates():
    db = _make_memory_session()
    dedup = JobDeduplicationService()

    j1 = {
        "title": "Backend Engineer",
        "company_name": "Acme AI",
        "location": "Bengaluru, India",
        "description": "Build FastAPI services with PostgreSQL.",
        "job_url": "https://jobs.acme.ai/backend?utm_source=greenhouse",
        "salary_text": "",
        "work_mode": "Hybrid",
        "employment_type": "Full-time",
    }
    j2_same_job_diff_source = {
        **j1,
        "job_url": "https://jobs.acme.ai/backend?utm_source=jooble",
    }
    j3_updated_desc = {
        **j1,
        "description": "Build FastAPI services with PostgreSQL, Redis, and LangGraph.",
    }

    c1 = dedup.canonicalize_url(j1["job_url"])
    c2 = dedup.canonicalize_url(j2_same_job_diff_source["job_url"])
    assert c1 == c2
    assert dedup.compute_dedup_hash(j1) == dedup.compute_dedup_hash(j2_same_job_diff_source)
    assert dedup.compute_content_hash(j1) != dedup.compute_content_hash(j3_updated_desc)

    job = DiscoveredJob(
        dedup_hash=dedup.compute_dedup_hash(j1),
        canonical_url=c1,
        job_url=j1["job_url"],
        platform="Greenhouse",
        title=j1["title"],
        company_name=j1["company_name"],
        location=j1["location"],
        description=j1["description"],
        content_hash=dedup.compute_content_hash(j1),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    dedup.upsert_source_attribution(db, job.id, "Greenhouse", j1["job_url"], "gh-1")
    dedup.upsert_source_attribution(db, job.id, "Jooble", j2_same_job_diff_source["job_url"], "jb-9")
    db.commit()

    attrs = db.query(JobSourceAttribution).filter_by(job_id=job.id).all()
    assert {a.platform for a in attrs} == {"Greenhouse", "Jooble"}


def test_expiry_detection_preserves_original_posted_at():
    db = _make_memory_session()
    old_posted = datetime.now(timezone.utc) - timedelta(days=60)
    fresh_posted = datetime.now(timezone.utc) - timedelta(days=2)

    old_job = DiscoveredJob(
        dedup_hash="h-old",
        canonical_url="https://example.com/old",
        job_url="https://example.com/old",
        platform="Greenhouse",
        title="Old Engineer",
        company_name="OldCo",
        location="India",
        description="Old role description text here.",
        posted_at=old_posted,
        last_seen_at=datetime.now(timezone.utc),
        job_status="active",
    )
    fresh_job = DiscoveredJob(
        dedup_hash="h-fresh",
        canonical_url="https://example.com/fresh",
        job_url="https://example.com/fresh",
        platform="Greenhouse",
        title="Fresh Engineer",
        company_name="FreshCo",
        location="India",
        description="Fresh role description text here.",
        posted_at=fresh_posted,
        last_seen_at=datetime.now(timezone.utc),
        job_status="active",
    )
    db.add_all([old_job, fresh_job])
    db.commit()

    marked = mark_expired_jobs(db, expiry_days=30)
    assert marked == 1
    db.refresh(old_job)
    db.refresh(fresh_job)
    assert old_job.job_status == "expired"
    assert old_job.posted_at.replace(tzinfo=timezone.utc) == old_posted
    assert fresh_job.job_status == "active"


def test_concurrent_ingestion_lock_skips_overlapping_runs():
    async def _run():
        lock = _get_lock()
        await lock.acquire()
        try:
            res = await run_ingestion_cycle(trigger_type="manual", search_mode="india")
            assert res["status"] == "skipped_concurrent"
        finally:
            lock.release()

    asyncio.run(_run())


def test_source_health_tracks_daily_requests_and_failure_statuses():
    db = _make_memory_session()
    row = record_source_health(
        db,
        source_id="jooble",
        name="Jooble",
        success=False,
        error_message="Rate limited (HTTP 429)",
        credential_status="rate_limited",
        rate_limit_status="rate_limited",
        requests_made=3,
    )
    assert row.status == "rate_limited"
    assert row.requests_used_today == 3
    row = record_source_health(
        db,
        source_id="jooble",
        name="Jooble",
        success=True,
        jobs_fetched=10,
        new_jobs=4,
        updated_jobs=2,
        duplicates_skipped=4,
        requests_made=2,
    )
    assert row.status == "healthy"
    assert row.new_jobs_last_run == 4
    assert row.updated_jobs_last_run == 2
    assert row.duplicates_last_run == 4
    assert row.requests_used_today == 5


def test_priority_b_india_sources_report_honestly_without_scraping():
    statuses = {s.id: s for s in JobSourceService().get_sources_status()}
    for src_id in ("foundit", "internshala", "shine", "apna", "unstop"):
        assert src_id in statuses
        assert statuses[src_id].connected is False
        assert "no scraping" in statuses[src_id].status_message.lower()


def test_company_boards_api_crud():
    client = TestClient(app)
    slug = "test-phase2-board-xyz"
    r_create = client.post(
        "/api/intelligence/boards",
        json={"provider": "ashby", "board_slug": slug, "company_name": "Test Phase2 Co"},
    )
    assert r_create.status_code == 201
    board_id = r_create.json()["id"]

    # Duplicate rejected with 409
    r_dup = client.post(
        "/api/intelligence/boards",
        json={"provider": "ashby", "board_slug": slug},
    )
    assert r_dup.status_code == 409

    # Toggle disabled
    r_patch = client.patch(f"/api/intelligence/boards/{board_id}", json={"enabled": False})
    assert r_patch.status_code == 200
    assert r_patch.json()["enabled"] is False

    # Cleanup
    r_del = client.delete(f"/api/intelligence/boards/{board_id}")
    assert r_del.status_code == 200
