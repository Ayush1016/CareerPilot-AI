from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import serialize_resume_analysis
from app.schemas.models import ActivityItem, DashboardOverviewResponse

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    metrics = repo.get_dashboard_metrics()

    recent_analyses_orm = repo.list_resume_analyses(limit=6)
    recent_analyses = [serialize_resume_analysis(a) for a in recent_analyses_orm]

    activities: List[ActivityItem] = []

    for a in recent_analyses_orm:
        fname = a.resume.filename if a.resume else f"Resume #{a.resume_id}"
        activities.append(
            ActivityItem(
                id=f"analysis-{a.id}",
                module="resume",
                title=f"Analyzed {fname}",
                subtitle=a.headline or "AI Resume Audit Completed",
                score=a.overall_score,
                created_at=a.created_at,
            )
        )

    for ats in repo.list_ats_analyses(limit=5):
        fname = ats.resume.filename if ats.resume else f"Resume #{ats.resume_id}"
        activities.append(
            ActivityItem(
                id=f"ats-{ats.id}",
                module="ats",
                title=f"ATS Scan: {ats.job_title}",
                subtitle=f"{fname} • {round(ats.keyword_coverage_pct, 1)}% keyword coverage",
                score=ats.ats_score,
                created_at=ats.created_at,
            )
        )

    for imp in repo.list_improvements(limit=5):
        label = imp.section_type.capitalize()
        activities.append(
            ActivityItem(
                id=f"improver-{imp.id}",
                module="improver",
                title=f"Improved {label} Section",
                subtitle=imp.target_role or "Factual AI Rewrite",
                score=None,
                created_at=imp.created_at,
            )
        )

    for jm in repo.list_job_matches(limit=5):
        company_suffix = f" at {jm.company_name}" if jm.company_name else ""
        activities.append(
            ActivityItem(
                id=f"match-{jm.id}",
                module="job_match",
                title=f"Job Match: {jm.role_title}{company_suffix}",
                subtitle=jm.verdict,
                score=jm.compatibility_score,
                created_at=jm.created_at,
            )
        )

    for sess in repo.list_interview_sessions(limit=5):
        answered = sum(1 for q in sess.questions if q.user_answer is not None)
        total_q = len(sess.questions)
        scored = [q.evaluation_score for q in sess.questions if q.evaluation_score is not None]
        avg_s = int(round(sum(scored) / len(scored))) if scored else None
        activities.append(
            ActivityItem(
                id=f"interview-{sess.id}",
                module="interview",
                title=f"Interview Prep: {sess.target_role}",
                subtitle=f"{answered}/{total_q} questions practiced ({sess.category_focus})",
                score=avg_s,
                created_at=sess.created_at,
            )
        )

    for app_entry in repo.list_applications()[:5]:
        activities.append(
            ActivityItem(
                id=f"app-{app_entry.id}",
                module="application",
                title=f"{app_entry.role_title} — {app_entry.company_name}",
                subtitle=f"Application Status: {app_entry.status}",
                score=app_entry.match_score,
                created_at=app_entry.updated_at,
            )
        )

    activities.sort(key=lambda item: item.created_at, reverse=True)

    return DashboardOverviewResponse(
        **metrics,
        recent_analyses=recent_analyses,
        recent_activities=activities[:12],
    )
