from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.models import AuditLog, CompanyBoard, DiscoveredJob, Resume
from app.services.ai_service import ai_service
from app.services.intelligence.career_intelligence_service import (
    CareerIntelligenceService,
    log_audit_event,
)
from app.services.intelligence.career_rag_service import CareerRAGService
from app.services.intelligence.notification_service import NotificationService
from app.services.intelligence.scheduler_service import (
    enrich_jobs_metadata,
    mark_expired_jobs,
    run_ingestion_cycle,
    scheduler_manager,
)
from app.services.intelligence.source_adapters import ensure_default_company_boards

router = APIRouter(prefix="/api/intelligence", tags=["Career Intelligence & Automation"])


class CareerChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    resume_id: Optional[int] = None


class RecruiterOutreachRequest(BaseModel):
    resume_id: int
    job_id: int
    tone: str = Field(default="concise", max_length=40)


class SchedulerConfigRequest(BaseModel):
    enabled: bool
    interval_hours: int = Field(default=6, ge=1, le=72)


class CompanyBoardCreateRequest(BaseModel):
    provider: str = Field(pattern="^(greenhouse|lever|ashby)$")
    board_slug: str = Field(min_length=1, max_length=120)
    company_name: Optional[str] = Field(default=None, max_length=180)


class CompanyBoardToggleRequest(BaseModel):
    enabled: bool


class NotificationPrefUpdateRequest(BaseModel):
    email_digest_enabled: Optional[bool] = None
    digest_email: Optional[str] = Field(default=None, max_length=255)
    frequency: Optional[str] = Field(default=None, max_length=40)
    min_match_alert_score: Optional[int] = Field(default=None, ge=0, le=100)
    quiet_hours_start: Optional[str] = Field(default=None, max_length=10)
    quiet_hours_end: Optional[str] = Field(default=None, max_length=10)
    expiry_alerts_enabled: Optional[bool] = None
    followup_reminders_enabled: Optional[bool] = None
    interview_reminders_enabled: Optional[bool] = None


# ---- Scheduler & Job Lifecycle (Phase 2) ----

@router.get("/scheduler/status")
def get_scheduler_status(db: Session = Depends(get_db)):
    return scheduler_manager.get_status(db)


@router.put("/scheduler/config")
def update_scheduler_config(payload: SchedulerConfigRequest, db: Session = Depends(get_db)):
    scheduler_manager.persist_config(db, enabled=payload.enabled, interval_hours=payload.interval_hours)
    log_audit_event(
        db,
        "scheduler_config_updated",
        "scheduler",
        detail=f"enabled={payload.enabled}, interval_hours={payload.interval_hours}",
    )
    return scheduler_manager.get_status(db)


# ---- Configurable Company Career Boards (Greenhouse / Lever / Ashby) ----

@router.get("/boards")
def list_company_boards(db: Session = Depends(get_db)):
    ensure_default_company_boards(db)
    rows = list(
        db.scalars(
            select(CompanyBoard).order_by(CompanyBoard.provider, CompanyBoard.company_name)
        ).all()
    )
    return [
        {
            "id": b.id,
            "provider": b.provider,
            "board_slug": b.board_slug,
            "company_name": b.company_name,
            "enabled": bool(b.enabled),
            "created_at": b.created_at.isoformat(),
        }
        for b in rows
    ]


@router.post("/boards", status_code=status.HTTP_201_CREATED)
def add_company_board(payload: CompanyBoardCreateRequest, db: Session = Depends(get_db)):
    ensure_default_company_boards(db)
    provider = payload.provider.lower().strip()
    slug = payload.board_slug.strip().lower()
    existing = db.scalars(
        select(CompanyBoard).where(
            CompanyBoard.provider == provider,
            CompanyBoard.board_slug == slug,
        )
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Board '{slug}' already exists for provider '{provider}'.",
        )
    board = CompanyBoard(
        provider=provider,
        board_slug=slug,
        company_name=(payload.company_name or slug.replace("-", " ").title()).strip(),
        enabled=1,
    )
    db.add(board)
    db.commit()
    db.refresh(board)
    log_audit_event(db, "company_board_added", "company_board", entity_id=str(board.id), detail=f"{provider}:{slug}")
    return {
        "id": board.id,
        "provider": board.provider,
        "board_slug": board.board_slug,
        "company_name": board.company_name,
        "enabled": bool(board.enabled),
        "created_at": board.created_at.isoformat(),
    }


@router.patch("/boards/{board_id}")
def toggle_company_board(
    board_id: int, payload: CompanyBoardToggleRequest, db: Session = Depends(get_db)
):
    board = db.get(CompanyBoard, board_id)
    if not board:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company board not found.")
    board.enabled = 1 if payload.enabled else 0
    db.commit()
    db.refresh(board)
    log_audit_event(
        db, "company_board_toggled", "company_board", entity_id=str(board.id), detail=f"enabled={payload.enabled}"
    )
    return {
        "id": board.id,
        "provider": board.provider,
        "board_slug": board.board_slug,
        "company_name": board.company_name,
        "enabled": bool(board.enabled),
        "created_at": board.created_at.isoformat(),
    }


@router.delete("/boards/{board_id}")
def delete_company_board(board_id: int, db: Session = Depends(get_db)):
    board = db.get(CompanyBoard, board_id)
    if not board:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company board not found.")
    detail = f"{board.provider}:{board.board_slug}"
    db.delete(board)
    db.commit()
    log_audit_event(db, "company_board_deleted", "company_board", entity_id=str(board_id), detail=detail)
    return {"deleted": True, "id": board_id}


@router.post("/scheduler/run")
async def trigger_manual_ingestion_cycle(
    search_mode: str = Query(default="india"),
    resume_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    result = await run_ingestion_cycle(
        trigger_type="manual", search_mode=search_mode, resume_id=resume_id
    )
    log_audit_event(
        db,
        "ingestion_run",
        "scheduler",
        entity_id=str(result["run_id"]),
        detail=f"mode={search_mode}, new={result['new_jobs']}, expired={result['expired_marked']}",
    )
    return result


@router.post("/jobs/check-expiry")
def run_expiry_and_enrichment(db: Session = Depends(get_db)):
    enriched = enrich_jobs_metadata(db)
    expired = mark_expired_jobs(db)
    alerts = NotificationService(db).generate_alerts()
    return {"enriched": enriched, "expired_marked": expired, "alerts_created": alerts["created"]}


# ---- Career Intelligence (Phase 6) ----

@router.get("/skill-gaps")
def get_skill_gaps(resume_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    return CareerIntelligenceService(db).get_skill_gap_and_roadmap(resume_id=resume_id)


@router.get("/companies")
def get_company_intelligence(db: Session = Depends(get_db)):
    return CareerIntelligenceService(db).get_company_intelligence()


@router.get("/salaries")
def get_salary_intelligence(db: Session = Depends(get_db)):
    return CareerIntelligenceService(db).get_salary_intelligence()


@router.get("/market-trends")
def get_market_trends(db: Session = Depends(get_db)):
    return CareerIntelligenceService(db).get_market_trends()


@router.get("/transitions")
def get_career_transitions(resume_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    return CareerIntelligenceService(db).get_career_transitions(resume_id=resume_id)


@router.get("/progress")
def get_progress_analytics(db: Session = Depends(get_db)):
    return CareerIntelligenceService(db).get_progress_analytics()


@router.post("/chat")
async def career_ai_chat(payload: CareerChatRequest, db: Session = Depends(get_db)):
    rag_chunks = CareerRAGService(db).retrieve_context(
        query=payload.question, resume_id=payload.resume_id, top_k=6
    )
    answer, model_used = await ai_service.chat_career_assistant(
        question=payload.question, context_chunks=rag_chunks
    )
    return {
        "question": payload.question,
        "answer": answer,
        "model_used": model_used,
        "sources": [
            {"source_type": c["source_type"], "source_label": c["source_label"]}
            for c in rag_chunks
        ],
    }


@router.post("/outreach")
async def generate_recruiter_outreach(
    payload: RecruiterOutreachRequest, db: Session = Depends(get_db)
):
    resume = db.get(Resume, payload.resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    job = db.get(DiscoveredJob, payload.job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    message, model_used = await ai_service.generate_recruiter_outreach(
        resume_text=resume.extracted_text,
        job_title=job.title,
        company_name=job.company_name,
        job_description=job.description,
        tone=payload.tone,
    )
    log_audit_event(db, "outreach_generated", "job", entity_id=str(job.id), detail=f"resume={resume.id}")
    return {"message": message, "model_used": model_used, "job_title": job.title, "company_name": job.company_name}


# ---- Notifications & Daily Digest (Phase 8) ----

@router.get("/notifications")
def list_notifications(
    unread_only: bool = Query(default=False),
    refresh: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    svc = NotificationService(db)
    if refresh:
        svc.generate_alerts()
    items = svc.list_notifications(unread_only=unread_only)
    return [
        {
            "id": n.id,
            "kind": n.kind,
            "title": n.title,
            "body": n.body,
            "link_workspace": n.link_workspace,
            "is_read": bool(n.is_read),
            "created_at": n.created_at.isoformat(),
        }
        for n in items
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, db: Session = Depends(get_db)):
    ok = NotificationService(db).mark_read(notification_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(db: Session = Depends(get_db)):
    count = NotificationService(db).mark_all_read()
    return {"marked_read": count}


@router.get("/notifications/preferences")
def get_notification_preferences(db: Session = Depends(get_db)):
    p = NotificationService(db).get_or_create_preferences()
    return {
        "email_digest_enabled": bool(p.email_digest_enabled),
        "digest_email": p.digest_email or "",
        "frequency": p.frequency,
        "min_match_alert_score": p.min_match_alert_score,
        "quiet_hours_start": p.quiet_hours_start or "22:00",
        "quiet_hours_end": p.quiet_hours_end or "07:00",
        "expiry_alerts_enabled": bool(p.expiry_alerts_enabled),
        "followup_reminders_enabled": bool(p.followup_reminders_enabled),
        "interview_reminders_enabled": bool(p.interview_reminders_enabled),
    }


@router.put("/notifications/preferences")
def update_notification_preferences(
    payload: NotificationPrefUpdateRequest, db: Session = Depends(get_db)
):
    p = NotificationService(db).update_preferences(payload.model_dump(exclude_unset=True))
    log_audit_event(db, "notification_prefs_updated", "preferences", entity_id=str(p.id))
    return get_notification_preferences(db)


@router.get("/notifications/digest-preview")
def get_digest_preview(db: Session = Depends(get_db)):
    return NotificationService(db).build_digest_preview()


# ---- Audit Logs (Phase 10) ----

@router.get("/audit-logs")
def list_audit_logs(limit: int = Query(default=40, ge=1, le=200), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)).all())
    return [
        {
            "id": r.id,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "detail": r.detail,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
