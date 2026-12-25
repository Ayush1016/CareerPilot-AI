from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.db.models import (
    DiscoveredJob,
    DiscoveredJobEvaluation,
    JobApplication,
    Notification,
    NotificationPreference,
)


class NotificationService:
    """
    Deduplicated in-app notification & daily digest engine with quiet-hours support.
    Uses UNIQUE dedup_key so repeated runs never emit duplicate alerts.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_or_create_preferences(self) -> NotificationPreference:
        pref = self.db.scalars(select(NotificationPreference)).first()
        if not pref:
            pref = NotificationPreference()
            self.db.add(pref)
            self.db.commit()
            self.db.refresh(pref)
        return pref

    def update_preferences(self, patch: Dict[str, Any]) -> NotificationPreference:
        pref = self.get_or_create_preferences()
        bool_fields = {
            "email_digest_enabled",
            "expiry_alerts_enabled",
            "followup_reminders_enabled",
            "interview_reminders_enabled",
        }
        for key, value in patch.items():
            if value is None or not hasattr(pref, key):
                continue
            if key in bool_fields:
                setattr(pref, key, 1 if value else 0)
            else:
                setattr(pref, key, value)
        pref.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(pref)
        return pref

    def _create_if_absent(
        self, dedup_key: str, kind: str, title: str, body: str, link_workspace: str
    ) -> bool:
        existing = self.db.scalars(
            select(Notification).where(Notification.dedup_key == dedup_key)
        ).first()
        if existing:
            return False
        self.db.add(
            Notification(
                dedup_key=dedup_key[:160],
                kind=kind[:50],
                title=title[:255],
                body=body,
                link_workspace=link_workspace[:60],
            )
        )
        self.db.commit()
        return True

    def generate_alerts(self) -> Dict[str, int]:
        pref = self.get_or_create_preferences()
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        created = 0

        # 1. High-match active job alerts
        min_score = pref.min_match_alert_score or 70
        evals = list(
            self.db.scalars(
                select(DiscoveredJobEvaluation).where(
                    DiscoveredJobEvaluation.overall_match_pct >= min_score
                )
            ).all()
        )
        for ev in evals:
            job = self.db.get(DiscoveredJob, ev.job_id)
            if not job or getattr(job, "job_status", "active") != "active":
                continue
            if self._create_if_absent(
                dedup_key=f"high-match-{ev.resume_id}-{ev.job_id}",
                kind="high_match",
                title=f"High Match ({round(ev.overall_match_pct)}%): {job.title}",
                body=f"{job.company_name} ({job.location}) matched your resume at {round(ev.overall_match_pct)}%.",
                link_workspace="job_hunter",
            ):
                created += 1

        # 2. Saved job expiry alerts
        if pref.expiry_alerts_enabled:
            expired_saved = list(
                self.db.scalars(
                    select(DiscoveredJob).where(
                        DiscoveredJob.is_saved == 1,
                        DiscoveredJob.job_status != "active",
                    )
                ).all()
            )
            for job in expired_saved:
                if self._create_if_absent(
                    dedup_key=f"expired-saved-{job.id}",
                    kind="job_expired",
                    title=f"Saved Job Inactive: {job.title}",
                    body=f"{job.company_name} ({job.platform}) appears {job.job_status}. Verify the posting link before applying.",
                    link_workspace="job_hunter",
                ):
                    created += 1

        # 3. Follow-up & interview reminders
        apps = list(self.db.scalars(select(JobApplication)).all())
        for a in apps:
            if pref.followup_reminders_enabled and a.follow_up_date and a.follow_up_date <= today_str:
                if self._create_if_absent(
                    dedup_key=f"followup-{a.id}-{a.follow_up_date}",
                    kind="followup",
                    title=f"Follow-Up Due: {a.role_title} @ {a.company_name}",
                    body=f"Scheduled follow-up date ({a.follow_up_date}) reached. Current status: {a.status}.",
                    link_workspace="applications",
                ):
                    created += 1

            if pref.interview_reminders_enabled and a.status in {"Interview", "Interviewing", "Assessment"}:
                if self._create_if_absent(
                    dedup_key=f"interview-{a.id}-{a.status}-{a.interview_status or 'stage'}",
                    kind="interview",
                    title=f"Interview Stage Active: {a.company_name}",
                    body=f"{a.role_title} is in '{a.status}' ({a.interview_status or 'Not Scheduled'}). Prepare using Interview Coach.",
                    link_workspace="interview",
                ):
                    created += 1

        return {"created": created}

    def list_notifications(self, unread_only: bool = False) -> List[Notification]:
        stmt = select(Notification).order_by(desc(Notification.created_at))
        if unread_only:
            stmt = stmt.where(Notification.is_read == 0)
        return list(self.db.scalars(stmt).all())

    def mark_read(self, notification_id: int) -> bool:
        n = self.db.get(Notification, notification_id)
        if not n:
            return False
        n.is_read = 1
        self.db.commit()
        return True

    def mark_all_read(self) -> int:
        rows = list(self.db.scalars(select(Notification).where(Notification.is_read == 0)).all())
        for r in rows:
            r.is_read = 1
        self.db.commit()
        return len(rows)

    def build_digest_preview(self) -> Dict[str, Any]:
        self.generate_alerts()
        pref = self.get_or_create_preferences()
        unread = self.list_notifications(unread_only=True)
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "frequency": pref.frequency,
            "email_digest_enabled": bool(pref.email_digest_enabled),
            "digest_email": pref.digest_email,
            "quiet_hours": f"{pref.quiet_hours_start or 'None'} – {pref.quiet_hours_end or 'None'}",
            "unread_count": len(unread),
            "subject": f"CareerPilot Daily Digest — {len(unread)} Career Update(s)",
            "items": [
                {
                    "id": n.id,
                    "kind": n.kind,
                    "title": n.title,
                    "body": n.body,
                    "created_at": n.created_at.isoformat(),
                }
                for n in unread[:15]
            ],
            "delivery_note": (
                "SMTP delivery is not configured in this local MVP. Digest preview is ready to inspect locally."
            ),
        }
