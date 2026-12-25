from datetime import datetime, timezone
from typing import Dict, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models import DiscoveredJob, JobApplication
from app.schemas.job_hunter import SmartTrackerAnalyticsResponse

CANONICAL_STATUSES = [
    "Discovered",
    "Shortlisted",
    "Ready to Apply",
    "Applied",
    "Assessment",
    "Interview",
    "Rejected",
    "Offer Received",
]

_STATUS_RANK = {name: idx for idx, name in enumerate(CANONICAL_STATUSES)}

_LEGACY_MAP = {
    "Saved": "Shortlisted",
    "Interviewing": "Interview",
    "Offer": "Offer Received",
}


def normalize_tracker_status(raw: str) -> str:
    return _LEGACY_MAP.get(raw, raw)


class ApplicationTrackingService:
    """
    Smart Application Tracker service managing full lifecycle tracking and
    real database-backed conversion analytics across all 8 career stages.
    """

    def __init__(self, db: Session):
        self.db = db

    def upsert_from_discovered_job(
        self,
        job: DiscoveredJob,
        status: str = "Shortlisted",
        resume_id: Optional[int] = None,
        tailored_resume_id: Optional[int] = None,
        resume_version_used: Optional[str] = None,
        match_score: Optional[int] = None,
        submission_mode: Optional[str] = None,
        confirmation_id: Optional[str] = None,
        applied_date: Optional[str] = None,
        notes: Optional[str] = None,
        preserve_advanced_status: bool = False,
    ) -> JobApplication:
        norm_status = normalize_tracker_status(status)
        stmt = select(JobApplication).where(JobApplication.discovered_job_id == job.id)
        existing = self.db.scalars(stmt).first()

        if existing:
            cur_norm = normalize_tracker_status(existing.status)
            if not (
                preserve_advanced_status
                and _STATUS_RANK.get(cur_norm, 0) > _STATUS_RANK.get(norm_status, 0)
            ):
                existing.status = norm_status
            if resume_id is not None:
                existing.resume_id = resume_id
            if tailored_resume_id is not None:
                existing.tailored_resume_id = tailored_resume_id
            if resume_version_used:
                existing.resume_version_used = resume_version_used
            if match_score is not None:
                existing.match_score = match_score
            if submission_mode:
                existing.submission_mode = submission_mode
            if confirmation_id:
                existing.confirmation_id = confirmation_id
            if applied_date:
                existing.applied_date = applied_date
            if notes:
                existing.notes = notes
            existing.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(existing)
            return existing

        entry = JobApplication(
            company_name=job.company_name,
            role_title=job.title,
            status=norm_status,
            platform=job.platform,
            location=job.location,
            job_url=job.job_url,
            salary_range=job.salary_text,
            applied_date=applied_date,
            interview_status="Not Scheduled",
            match_score=match_score,
            resume_id=resume_id,
            tailored_resume_id=tailored_resume_id,
            resume_version_used=resume_version_used,
            discovered_job_id=job.id,
            submission_mode=submission_mode,
            confirmation_id=confirmation_id,
            notes=notes,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def get_analytics(self) -> SmartTrackerAnalyticsResponse:
        apps = list(self.db.scalars(select(JobApplication)).all())
        by_status: Dict[str, int] = {s: 0 for s in CANONICAL_STATUSES}
        by_platform: Dict[str, int] = {}
        by_interview: Dict[str, int] = {}
        scores = []
        applied_or_beyond = 0
        interview_or_offer = 0
        offers = 0
        upcoming_follow_ups = 0
        today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        for a in apps:
            st = normalize_tracker_status(a.status)
            by_status[st] = by_status.get(st, 0) + 1
            plat = a.platform or "Manual"
            by_platform[plat] = by_platform.get(plat, 0) + 1
            ist = a.interview_status or "Not Scheduled"
            by_interview[ist] = by_interview.get(ist, 0) + 1

            if a.match_score is not None:
                scores.append(a.match_score)
            if st in {"Applied", "Assessment", "Interview", "Offer Received"}:
                applied_or_beyond += 1
            if st in {"Interview", "Offer Received"}:
                interview_or_offer += 1
            if st == "Offer Received":
                offers += 1
            if a.follow_up_date and a.follow_up_date >= today_iso:
                upcoming_follow_ups += 1

        avg_score = round(sum(scores) / len(scores), 1) if scores else None

        return SmartTrackerAnalyticsResponse(
            total_tracked=len(apps),
            by_status=by_status,
            by_platform=by_platform,
            by_interview_status=by_interview,
            avg_match_score=avg_score,
            applied_or_beyond_count=applied_or_beyond,
            interview_or_offer_count=interview_or_offer,
            offers_count=offers,
            upcoming_follow_ups_count=upcoming_follow_ups,
        )
