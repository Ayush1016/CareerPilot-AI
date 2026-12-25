from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf  # type: ignore

from app.db.database import Base, get_db
from app.db.models import DiscoveredJob, JobApplication
from app.main import app
from app.services.intelligence.notification_service import NotificationService
from app.services.intelligence.scam_detector import assess_job_scam_risk, classify_job_category
from app.services.intelligence.scheduler_service import enrich_jobs_metadata, mark_expired_jobs
from app.services.intelligence.source_adapters import record_source_health


@pytest.fixture()
def db_and_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield TestingSessionLocal, client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def _make_resume_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (48, 60),
        (
            "Ananya Singh\n"
            "AI Backend Engineer\n"
            "ananya@example.com | Bengaluru, India\n\n"
            "EXPERIENCE\n"
            "Software Engineer | CloudScale Labs\n"
            "Jan 2024 - Present\n"
            "- Built FastAPI, Python, LangChain, RAG, and PostgreSQL services.\n\n"
            "EDUCATION\n"
            "B.Tech Computer Science, IIIT Hyderabad (2019 - 2023)"
        ),
    )
    out = doc.tobytes()
    doc.close()
    return out


def test_scam_risk_and_job_category():
    low = assess_job_scam_risk(
        "Senior Backend Engineer",
        "Databricks",
        "https://boards.greenhouse.io/databricks/jobs/12345",
        "We are seeking a backend engineer with experience building distributed APIs in Python and PostgreSQL. Great benefits and clear interview loop.",
    )
    assert low["level"] == "low"

    high = assess_job_scam_risk(
        "Urgent Hiring No Experience Needed",
        "Unknown",
        "invalid-url",
        "Contact on Telegram only and pay registration fee for instant offer via gmail.com!",
    )
    assert high["level"] == "high"
    assert len(high["flags"]) >= 3

    assert classify_job_category("GenAI & LLM Engineer") == "AI / GenAI & ML"
    assert classify_job_category("Frontend React Developer") == "Frontend Engineering"
    assert classify_job_category("DevOps / SRE Engineer") == "Cloud / DevOps & SRE"


def test_sources_include_ashby_and_jooble(db_and_client):
    _Session, client = db_and_client
    sources = client.get("/api/job-hunter/sources").json()
    ids = {s["id"] for s in sources}
    assert {"greenhouse", "lever", "ashby", "jooble", "adzuna", "remotive", "arbeitnow", "themuse", "linkedin", "naukri"}.issubset(ids)


def test_intelligence_expiry_notifications_dedup_and_audit(db_and_client):
    SessionLocal, client = db_and_client

    # Upload resume
    up = client.post(
        "/api/resumes/upload",
        files={"file": ("ananya.pdf", _make_resume_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    rid = up.json()["id"]

    # Add fresh job & stale saved job
    fresh = client.post(
        "/api/job-hunter/jobs/manual",
        json={
            "job_url": "https://boards.greenhouse.io/acme/jobs/1",
            "title": "AI Engineer",
            "company_name": "Acme AI",
            "location": "Bengaluru, India",
            "work_mode": "Hybrid",
            "salary_text": "₹18–26 LPA",
            "description": "Hiring an AI Engineer experienced in Python, FastAPI, LangChain, RAG, PostgreSQL, Docker, and Kubernetes.",
            "resume_id": rid,
        },
    )
    assert fresh.status_code == 201
    fresh_id = fresh.json()["id"]

    # Seed an old saved job directly in DB to verify expiry detection
    old_time = datetime.now(timezone.utc) - timedelta(days=50)
    with SessionLocal() as db:
        old_job = DiscoveredJob(
            dedup_hash="old-hash-12345",
            canonical_url="https://example.com/old-job",
            job_url="https://example.com/old-job",
            platform="Manual",
            title="Python Developer",
            company_name="OldCo",
            location="Noida, India",
            country="India",
            region_scope="india",
            work_mode="On-site",
            employment_type="Full-time",
            description="Old role requiring Python and FastAPI.",
            posted_at=old_time,
            discovered_at=old_time,
            last_seen_at=old_time,
            is_saved=1,
            job_status="active",
        )
        db.add(old_job)
        db.add(
            JobApplication(
                company_name="Acme AI",
                role_title="AI Engineer",
                status="Interview",
                interview_status="Technical Round 1",
                follow_up_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            )
        )
        db.commit()

        enrich_jobs_metadata(db)
        expired_count = mark_expired_jobs(db, expiry_days=30)
        assert expired_count == 1

        record_source_health(db, "greenhouse", "Greenhouse", success=True, jobs_fetched=10)
        record_source_health(db, "jooble", "Jooble", success=False, error_message="API key missing")

        # Run notification generation TWICE -> second run must create 0 duplicates
        ns = NotificationService(db)
        first = ns.generate_alerts()
        second = ns.generate_alerts()
        assert first["created"] >= 2
        assert second["created"] == 0

    # Verify intelligence endpoints
    sg = client.get(f"/api/intelligence/skill-gaps?resume_id={rid}").json()
    assert sg["jobs_analyzed"] >= 1
    assert len(sg["roadmap"]) >= 1

    companies = client.get("/api/intelligence/companies").json()
    assert any(c["company_name"] == "Acme AI" for c in companies)

    salaries = client.get("/api/intelligence/salaries").json()
    assert salaries["jobs_with_disclosed_salary"] >= 1

    trends = client.get("/api/intelligence/market-trends").json()
    assert trends["active_jobs"] == 1
    assert trends["expired_or_inactive_jobs"] == 1

    transitions = client.get(f"/api/intelligence/transitions?resume_id={rid}").json()
    assert len(transitions) >= 3

    prog = client.get("/api/intelligence/progress").json()
    assert prog["total_resumes"] == 1
    assert prog["total_applications"] == 1

    # Preferences & digest preview
    upd = client.put(
        "/api/intelligence/notifications/preferences",
        json={"min_match_alert_score": 60, "quiet_hours_start": "23:00", "quiet_hours_end": "07:00"},
    )
    assert upd.status_code == 200
    assert upd.json()["min_match_alert_score"] == 60

    digest = client.get("/api/intelligence/notifications/digest-preview").json()
    assert digest["unread_count"] >= 2
    assert len(client.get("/api/intelligence/audit-logs").json()) >= 1

    # Scheduler status & config
    sched = client.put("/api/intelligence/scheduler/config", json={"enabled": True, "interval_hours": 6}).json()
    assert sched["enabled"] is True
    assert len(sched["source_health"]) == 2
    assert fresh_id is not None
