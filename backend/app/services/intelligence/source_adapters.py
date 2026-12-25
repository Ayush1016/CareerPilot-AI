import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db.models import CompanyBoard, SourceHealth
from app.services.job_hunter.job_normalization_service import (
    ALL_INDIA_TOKENS,
    location_matches_global_country,
    location_matches_india_city,
)
from app.services.job_hunter.taxonomy import is_relevant_tech_role_title, is_unrelated_non_tech_title

DEFAULT_GREENHOUSE_BOARDS: List[Tuple[str, str]] = [
    ("databricks", "Databricks"),
    ("stripe", "Stripe"),
    ("mongodb", "MongoDB"),
    ("rubrik", "Rubrik"),
    ("gitlab", "GitLab"),
    ("twilio", "Twilio"),
]


class SourceAdapterError(Exception):
    """Structured error carrying normalized status classification."""

    def __init__(
        self,
        message: str,
        status: str = "temporarily_unavailable",
        rate_limit_status: str = "ok",
        retry_after_seconds: Optional[float] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.rate_limit_status = rate_limit_status
        self.retry_after_seconds = retry_after_seconds


@dataclass
class AdapterFetchOutcome:
    source_id: str
    name: str
    jobs: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "working"
    credential_status: str = "working"
    rate_limit_status: str = "ok"
    requests_made: int = 0
    error: Optional[str] = None
    status_detail: Optional[str] = None


def _parse_retry_after(header_val: Optional[str]) -> Optional[float]:
    if not header_val:
        return None
    try:
        return max(0.0, float(header_val.strip()))
    except ValueError:
        return None


async def request_json_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    max_retries: int = 2,
    backoff_base: float = 0.4,
    **kwargs: Any,
) -> Tuple[Any, int]:
    """
    Execute an HTTP request returning (parsed_json, requests_made).
    - Classifies 401/403 as `access_denied` (no retry).
    - Classifies 429 as `rate_limited` with Retry-After metadata.
    - Retries transient 5xx / timeout / network errors with exponential backoff.
    - Rejects malformed JSON with a clear error instead of crashing ingestion.
    """
    requests_made = 0
    last_exc: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        requests_made += 1
        try:
            resp = await client.request(method, url, **kwargs)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            last_exc = exc
            if attempt < max_retries:
                await asyncio.sleep(backoff_base * (2 ** attempt))
                continue
            raise SourceAdapterError(
                f"Network/timeout error reaching {url}: {exc}",
                status="temporarily_unavailable",
            ) from exc

        if resp.status_code in (401, 403):
            raise SourceAdapterError(
                f"Access denied (HTTP {resp.status_code}) by provider.",
                status="access_denied",
            )
        if resp.status_code == 429:
            retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
            raise SourceAdapterError(
                f"Rate limited (HTTP 429)"
                + (f"; retry after {retry_after:.0f}s." if retry_after is not None else "."),
                status="rate_limited",
                rate_limit_status="rate_limited",
                retry_after_seconds=retry_after,
            )
        if resp.status_code == 404:
            raise SourceAdapterError(
                f"Board or endpoint not found (HTTP 404): {url}",
                status="temporarily_unavailable",
            )
        if resp.status_code >= 500:
            last_exc = RuntimeError(f"HTTP {resp.status_code}")
            if attempt < max_retries:
                await asyncio.sleep(backoff_base * (2 ** attempt))
                continue
            raise SourceAdapterError(
                f"Provider returned HTTP {resp.status_code}.",
                status="temporarily_unavailable",
            )
        if resp.status_code >= 400:
            raise SourceAdapterError(
                f"Provider rejected request (HTTP {resp.status_code}).",
                status="error",
            )

        try:
            return resp.json(), requests_made
        except ValueError as exc:
            raise SourceAdapterError(
                f"Malformed JSON response from {url}.",
                status="temporarily_unavailable",
            ) from exc

    raise SourceAdapterError(
        f"Request failed after retries: {last_exc}",
        status="temporarily_unavailable",
    )


def ensure_default_company_boards(db: Session) -> int:
    """
    Seed configurable Greenhouse/Lever/Ashby company boards from defaults and `.env`
    only when the table is empty so user additions/removals persist cleanly.
    """
    existing = db.scalars(select(CompanyBoard).limit(1)).first()
    if existing is not None:
        return 0

    settings = get_settings()
    to_seed: List[Tuple[str, str, str]] = [
        ("greenhouse", slug, name) for slug, name in DEFAULT_GREENHOUSE_BOARDS
    ]
    seen = {("greenhouse", slug) for slug, _ in DEFAULT_GREENHOUSE_BOARDS}

    for slug in settings.greenhouse_boards:
        key = ("greenhouse", slug.lower())
        if key not in seen:
            seen.add(key)
            to_seed.append(("greenhouse", slug.lower(), slug.replace("-", " ").title()))
    for slug in settings.lever_sites:
        key = ("lever", slug.lower())
        if key not in seen:
            seen.add(key)
            to_seed.append(("lever", slug.lower(), slug.replace("-", " ").title()))
    for slug in settings.ashby_boards:
        key = ("ashby", slug.lower())
        if key not in seen:
            seen.add(key)
            to_seed.append(("ashby", slug.lower(), slug.replace("-", " ").title()))

    for provider, board_slug, company_name in to_seed:
        db.add(
            CompanyBoard(
                provider=provider,
                board_slug=board_slug,
                company_name=company_name,
                enabled=1,
            )
        )
    db.commit()
    return len(to_seed)


def get_enabled_boards(db: Session, provider: str) -> List[str]:
    ensure_default_company_boards(db)
    rows = db.scalars(
        select(CompanyBoard)
        .where(CompanyBoard.provider == provider.lower(), CompanyBoard.enabled == 1)
        .order_by(CompanyBoard.company_name)
    ).all()
    return [r.board_slug for r in rows]


async def fetch_ashby_jobs(
    client: httpx.AsyncClient,
    boards: List[str],
    keywords_lower: set[str],
    mode: str,
    country: Optional[str],
    city: Optional[str],
    limit: int,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Legitimate public Ashby Posting API adapter.
    Official docs: https://developers.ashbyhq.com/docs/public-job-posting-api
    Returns (jobs, requests_made).
    """
    results: List[Dict[str, Any]] = []
    requests_made = 0
    for slug in boards[:10]:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        try:
            payload, reqs = await request_json_with_retry(
                client, "GET", url, params={"includeCompensation": "true"}, max_retries=1
            )
            requests_made += reqs
        except SourceAdapterError as exc:
            if exc.status in ("access_denied", "rate_limited"):
                raise
            # Single board 404/failure should not abort remaining configured boards
            requests_made += 1
            continue

        if not isinstance(payload, dict):
            continue
        postings = payload.get("jobs") or []
        if not isinstance(postings, list):
            continue
        for p in postings:
            if not isinstance(p, dict):
                continue
            title = str(p.get("title") or "")
            if not is_relevant_tech_role_title(title):
                continue
            loc = str(p.get("location") or ("Remote" if p.get("isRemote") else "Unspecified"))
            wm = "Remote" if p.get("isRemote") else ("Hybrid" if "hybrid" in loc.lower() else "On-site")
            if mode == "india":
                if not any(tok in loc.lower() for tok in ALL_INDIA_TOKENS):
                    continue
                if city and city not in {"All India", ""} and not location_matches_india_city(loc, wm, city):
                    continue
            else:
                if not location_matches_global_country(loc, country, city):
                    continue

            if keywords_lower and not (
                any(kw in title.lower() for kw in keywords_lower)
                or any(w in title.lower() for w in ["engineer", "developer", "ai", "ml", "data", "software"])
            ):
                continue

            desc = str(p.get("descriptionPlain") or p.get("descriptionHtml") or title)
            results.append(
                {
                    "external_id": f"ashby-{slug}-{p.get('id', '')}",
                    "title": title,
                    "company_name": slug.replace("-", " ").title(),
                    "location": loc,
                    "work_mode": wm,
                    "employment_type": str(p.get("employmentType") or "Full-time"),
                    "description": desc,
                    "job_url": str(p.get("jobUrl") or p.get("applyUrl") or ""),
                    "platform": "Ashby",
                    "posted_at": p.get("publishedAt"),
                }
            )
            if len(results) >= limit:
                return results, requests_made
    return results, requests_made


async def fetch_jooble_jobs(
    client: httpx.AsyncClient,
    api_key: str,
    query: str,
    location: str,
    limit: int,
    max_pages: int = 2,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Legitimate credentialed Jooble REST API adapter with pagination.
    Requires JOOBLE_API_KEY in backend/.env.
    Returns (jobs, requests_made).
    """
    if not api_key or not api_key.strip():
        raise SourceAdapterError("JOOBLE_API_KEY is not configured.", status="missing_credentials")

    url = f"https://jooble.org/api/{api_key.strip()}"
    results: List[Dict[str, Any]] = []
    requests_made = 0

    for page in range(1, max_pages + 1):
        data, reqs = await request_json_with_retry(
            client,
            "POST",
            url,
            json={"keywords": query, "location": location, "page": page},
            headers={"Content-Type": "application/json"},
            max_retries=1,
        )
        requests_made += reqs
        if not isinstance(data, dict):
            break
        jobs = data.get("jobs") or []
        if not isinstance(jobs, list) or not jobs:
            break
        for item in jobs:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "")
            if is_unrelated_non_tech_title(title):
                continue
            results.append(
                {
                    "external_id": f"jooble-{item.get('id', '')}",
                    "title": title,
                    "company_name": str(item.get("company") or "Company"),
                    "location": str(item.get("location") or location or "Unspecified"),
                    "employment_type": str(item.get("type") or "Full-time"),
                    "salary_text": str(item.get("salary") or "") or None,
                    "description": str(item.get("snippet") or title),
                    "job_url": str(item.get("link") or ""),
                    "platform": "Jooble",
                    "posted_at": item.get("updated"),
                }
            )
            if len(results) >= limit:
                return results, requests_made
        # Stop if provider returned fewer results than a typical page
        if len(jobs) < 10:
            break
    return results, requests_made


def record_source_health(
    db: Session,
    source_id: str,
    name: str,
    success: bool,
    jobs_fetched: int = 0,
    error_message: Optional[str] = None,
    refresh_interval_hours: int = 6,
    *,
    credential_status: Optional[str] = None,
    status_detail: Optional[str] = None,
    new_jobs: int = 0,
    updated_jobs: int = 0,
    duplicates_skipped: int = 0,
    expired_marked: int = 0,
    rate_limit_status: str = "ok",
    requests_made: int = 0,
) -> SourceHealth:
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%d")
    stmt = select(SourceHealth).where(SourceHealth.source_id == source_id)
    row = db.scalars(stmt).first()
    if not row:
        row = SourceHealth(
            source_id=source_id,
            name=name,
            refresh_interval_hours=refresh_interval_hours,
        )
        db.add(row)

    row.name = name
    row.last_run_at = now
    row.total_runs = (row.total_runs or 0) + 1
    row.jobs_fetched_last_run = jobs_fetched
    row.new_jobs_last_run = new_jobs
    row.updated_jobs_last_run = updated_jobs
    row.duplicates_last_run = duplicates_skipped
    row.expired_last_run = expired_marked
    row.rate_limit_status = rate_limit_status

    if row.requests_reset_date != today_str:
        row.requests_reset_date = today_str
        row.requests_used_today = requests_made
    else:
        row.requests_used_today = (row.requests_used_today or 0) + requests_made

    if success:
        row.status = "healthy"
        row.credential_status = credential_status or "working"
        row.status_detail = status_detail or "Last ingestion succeeded."
        row.last_success_at = now
        row.last_error = None
        row.consecutive_failures = 0
    else:
        row.consecutive_failures = (row.consecutive_failures or 0) + 1
        row.credential_status = credential_status or "temporarily_unavailable"
        if credential_status in ("missing_credentials", "access_denied", "rate_limited"):
            row.status = credential_status
        else:
            row.status = "error" if row.consecutive_failures >= 2 else "degraded"
        row.last_error = (error_message or "Unknown error")[:500]
        row.status_detail = status_detail or row.last_error

    db.commit()
    db.refresh(row)
    return row
