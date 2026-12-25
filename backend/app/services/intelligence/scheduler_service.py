import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db.database import SessionLocal
from app.db.models import DiscoveredJob, IngestionRun, Resume, SchedulerState, SourceHealth
from app.schemas.job_hunter import DiscoverJobsRequest
from app.services.intelligence.notification_service import NotificationService
from app.services.intelligence.scam_detector import assess_job_scam_risk, classify_job_category
from app.services.intelligence.source_adapters import (
    ensure_default_company_boards,
    record_source_health,
)
from app.services.job_hunter.job_discovery_service import JobDiscoveryService

_ingestion_lock: Optional[asyncio.Lock] = None


def _get_lock() -> asyncio.Lock:
    global _ingestion_lock
    if _ingestion_lock is None:
        _ingestion_lock = asyncio.Lock()
    return _ingestion_lock


def _get_or_create_scheduler_state(db: Session) -> SchedulerState:
    settings = get_settings()
    state = db.get(SchedulerState, 1)
    if state is None:
        state = SchedulerState(
            id=1,
            enabled=1 if settings.job_scheduler_enabled else 0,
            interval_hours=settings.job_refresh_interval_hours,
            is_running=0,
        )
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def mark_expired_jobs(db: Session, expiry_days: Optional[int] = None) -> int:
    """
    Detect and mark stale/expired jobs deterministically.
    Never alters original posted_at dates.
    """
    settings = get_settings()
    days = expiry_days if expiry_days is not None else settings.job_expiry_days
    now = datetime.now(timezone.utc)
    seen_cutoff = now - timedelta(days=days)
    posted_cutoff = now - timedelta(days=max(days + 15, 45))

    marked = 0
    jobs = list(
        db.scalars(select(DiscoveredJob).where(DiscoveredJob.job_status == "active")).all()
    )
    for j in jobs:
        last_seen = j.last_seen_at if j.last_seen_at.tzinfo else j.last_seen_at.replace(tzinfo=timezone.utc)
        posted_old = False
        if j.posted_at:
            p_dt = j.posted_at if j.posted_at.tzinfo else j.posted_at.replace(tzinfo=timezone.utc)
            posted_old = p_dt < posted_cutoff
        if last_seen < seen_cutoff or posted_old:
            j.job_status = "expired"
            marked += 1
    if marked > 0:
        db.commit()
    return marked


def enrich_jobs_metadata(db: Session) -> int:
    """Backfill deterministic job_category and scam_risk metadata on stored jobs."""
    updated = 0
    for j in db.scalars(select(DiscoveredJob)).all():
        cat = classify_job_category(j.title, j.description)
        risk = assess_job_scam_risk(j.title, j.company_name, j.job_url, j.description)
        j.job_category = cat
        j.scam_risk_level = str(risk["level"])
        j.scam_risk_flags_json = json.dumps(risk["flags"])
        updated += 1
    db.commit()
    return updated


async def run_ingestion_cycle(
    trigger_type: str = "manual",
    search_mode: str = "india",
    resume_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Full ingestion & reconciliation cycle (Celery Beat-compatible pure async task).
    Uses an asyncio concurrency lock + persistent SchedulerState to prevent overlapping runs.
    """
    lock = _get_lock()
    if lock.locked():
        return {
            "run_id": None,
            "trigger_type": trigger_type,
            "search_mode": search_mode,
            "status": "skipped_concurrent",
            "sources_queried": [],
            "total_fetched": 0,
            "new_jobs": 0,
            "updated_jobs": 0,
            "duplicates_skipped": 0,
            "expired_marked": 0,
            "errors": ["Another ingestion cycle is already running."],
        }

    async with lock:
        started = datetime.now(timezone.utc)
        errors: List[str] = []
        sources_queried: List[str] = []
        total_fetched = 0
        new_jobs = 0
        updated_jobs = 0
        duplicates_skipped = 0
        expired_marked = 0

        with SessionLocal() as db:
            ensure_default_company_boards(db)
            state = _get_or_create_scheduler_state(db)
            run = IngestionRun(
                trigger_type=trigger_type,
                search_mode=search_mode,
                started_at=started,
                status="running",
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            state.is_running = 1
            state.active_run_id = run.id
            db.commit()

            try:
                target_resume = (
                    db.get(Resume, resume_id)
                    if resume_id is not None
                    else (
                        db.scalars(select(Resume).where(Resume.is_active == 1)).first()
                        or db.scalars(select(Resume).order_by(desc(Resume.created_at))).first()
                    )
                )
                if target_resume:
                    summary, outcomes, source_metrics = await JobDiscoveryService(db).discover_for_resume_detailed(
                        DiscoverJobsRequest(
                            resume_id=target_resume.id,
                            search_mode="global" if search_mode == "global" else "india",
                            max_per_source=10,
                        )
                    )
                    sources_queried = summary.sources_queried
                    total_fetched = summary.total_fetched
                    new_jobs = summary.newly_stored
                    duplicates_skipped = summary.duplicates_skipped
                    errors = summary.source_warnings
                    updated_jobs = sum(m.get("updated", 0) for m in source_metrics.values())

                    interval_h = state.interval_hours or get_settings().job_refresh_interval_hours
                    for outcome in outcomes:
                        m = source_metrics.get(outcome.source_id, {})
                        record_source_health(
                            db=db,
                            source_id=outcome.source_id,
                            name=outcome.name,
                            success=outcome.error is None,
                            jobs_fetched=len(outcome.jobs),
                            error_message=outcome.error,
                            refresh_interval_hours=interval_h,
                            credential_status=outcome.credential_status,
                            status_detail=outcome.status_detail,
                            new_jobs=m.get("new", 0),
                            updated_jobs=m.get("updated", 0),
                            duplicates_skipped=m.get("duplicates", 0),
                            rate_limit_status=outcome.rate_limit_status,
                            requests_made=outcome.requests_made,
                        )
                else:
                    errors.append("No active resume available for automated discovery.")

                enrich_jobs_metadata(db)
                expired_marked = mark_expired_jobs(db)
                NotificationService(db).generate_alerts()

                run.status = "completed_with_warnings" if errors else "completed"
            except Exception as exc:
                run.status = "failed"
                errors.append(str(exc))

            finished = datetime.now(timezone.utc)
            run.finished_at = finished
            run.sources_queried_json = json.dumps(sources_queried)
            run.total_fetched = total_fetched
            run.new_jobs = new_jobs
            run.updated_jobs = updated_jobs
            run.duplicates_skipped = duplicates_skipped
            run.expired_marked = expired_marked
            run.errors_json = json.dumps(errors)

            state.is_running = 0
            state.active_run_id = None
            state.last_run_at = finished
            state.next_run_at = finished + timedelta(hours=max(1, state.interval_hours))
            db.commit()

            return {
                "run_id": run.id,
                "trigger_type": trigger_type,
                "search_mode": search_mode,
                "status": run.status,
                "sources_queried": sources_queried,
                "total_fetched": total_fetched,
                "new_jobs": new_jobs,
                "updated_jobs": updated_jobs,
                "duplicates_skipped": duplicates_skipped,
                "expired_marked": expired_marked,
                "errors": errors,
            }


class JobSchedulerManager:
    """
    Persistent local asyncio scheduler (defaults to disabled until enabled via config or UI).
    Runs the same Celery Beat-compatible `run_ingestion_cycle` every `interval_hours`,
    hydrates state from SQLite on restart, and prevents overlapping executions.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self.enabled: bool = settings.job_scheduler_enabled
        self.interval_hours: int = settings.job_refresh_interval_hours
        self._task: Optional[asyncio.Task[None]] = None

    def hydrate_from_db(self) -> None:
        with SessionLocal() as db:
            ensure_default_company_boards(db)
            state = _get_or_create_scheduler_state(db)
            self.enabled = bool(state.enabled)
            self.interval_hours = max(1, state.interval_hours or 6)
            # Clear stale running flag left behind by an unexpected process restart
            if state.is_running:
                state.is_running = 0
                state.active_run_id = None
                db.commit()

    def persist_config(self, db: Session, enabled: bool, interval_hours: int) -> SchedulerState:
        self.enabled = enabled
        self.interval_hours = max(1, interval_hours)
        state = _get_or_create_scheduler_state(db)
        state.enabled = 1 if enabled else 0
        state.interval_hours = self.interval_hours
        if enabled:
            base = state.last_run_at or datetime.now(timezone.utc)
            if base.tzinfo is None:
                base = base.replace(tzinfo=timezone.utc)
            state.next_run_at = base + timedelta(hours=self.interval_hours)
        else:
            state.next_run_at = None
        db.commit()
        db.refresh(state)
        return state

    def start(self) -> None:
        try:
            self.hydrate_from_db()
        except Exception:
            pass
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(max(300, self.interval_hours * 3600))
            if self.enabled:
                await run_ingestion_cycle(trigger_type="scheduled", search_mode="india")

    def get_status(self, db: Session) -> Dict[str, Any]:
        state = _get_or_create_scheduler_state(db)
        self.enabled = bool(state.enabled)
        self.interval_hours = max(1, state.interval_hours or 6)
        runs = list(
            db.scalars(select(IngestionRun).order_by(desc(IngestionRun.started_at)).limit(10)).all()
        )
        health = list(db.scalars(select(SourceHealth).order_by(SourceHealth.name)).all())
        return {
            "enabled": bool(state.enabled),
            "interval_hours": self.interval_hours,
            "is_running": bool(state.is_running),
            "last_run_at": state.last_run_at.isoformat() if state.last_run_at else None,
            "next_run_at": state.next_run_at.isoformat() if state.next_run_at else None,
            "scheduler_engine": "Persistent Local AsyncIO (Celery Beat-compatible task runner)",
            "recent_runs": [
                {
                    "id": r.id,
                    "trigger_type": r.trigger_type,
                    "search_mode": r.search_mode,
                    "status": r.status,
                    "started_at": r.started_at.isoformat(),
                    "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                    "sources_queried": json.loads(r.sources_queried_json or "[]"),
                    "total_fetched": r.total_fetched,
                    "new_jobs": r.new_jobs,
                    "updated_jobs": r.updated_jobs,
                    "duplicates_skipped": r.duplicates_skipped,
                    "expired_marked": r.expired_marked,
                    "errors": json.loads(r.errors_json or "[]"),
                }
                for r in runs
            ],
            "source_health": [
                {
                    "source_id": h.source_id,
                    "name": h.name,
                    "status": h.status,
                    "credential_status": getattr(h, "credential_status", "configured") or "configured",
                    "status_detail": getattr(h, "status_detail", None),
                    "refresh_interval_hours": h.refresh_interval_hours,
                    "last_run_at": h.last_run_at.isoformat() if h.last_run_at else None,
                    "last_success_at": h.last_success_at.isoformat() if h.last_success_at else None,
                    "last_error": h.last_error,
                    "jobs_fetched_last_run": h.jobs_fetched_last_run,
                    "new_jobs_last_run": getattr(h, "new_jobs_last_run", 0) or 0,
                    "updated_jobs_last_run": getattr(h, "updated_jobs_last_run", 0) or 0,
                    "duplicates_last_run": getattr(h, "duplicates_last_run", 0) or 0,
                    "expired_last_run": getattr(h, "expired_last_run", 0) or 0,
                    "rate_limit_status": getattr(h, "rate_limit_status", "ok") or "ok",
                    "requests_used_today": getattr(h, "requests_used_today", 0) or 0,
                    "total_runs": h.total_runs,
                    "consecutive_failures": h.consecutive_failures,
                }
                for h in health
            ],
        }


scheduler_manager = JobSchedulerManager()
