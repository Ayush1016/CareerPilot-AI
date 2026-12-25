import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload
from app.db.models import (
    AuditLog,
    DiscoveredJob,
    DiscoveredJobEvaluation,
    JobApplication,
    Resume,
)
from app.services.job_hunter.currency_service import currency_service
from app.services.job_hunter.resume_profile_service import ResumeProfileService
from app.services.job_hunter.taxonomy import ROLE_ARCHETYPES, extract_canonical_skills


def log_audit_event(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    detail: str = "",
) -> None:
    try:
        db.add(
            AuditLog(
                action=action[:80],
                entity_type=entity_type[:60],
                entity_id=str(entity_id)[:80] if entity_id is not None else None,
                detail=(detail or "")[:1000],
            )
        )
        db.commit()
    except Exception:
        db.rollback()


class CareerIntelligenceService:
    """
    Deterministic Career Intelligence backed strictly by actual stored resumes,
    discovered jobs, evaluations, and applications (zero fabricated statistics).
    """

    def __init__(self, db: Session):
        self.db = db
        self.profile_service = ResumeProfileService(db)

    def _resolve_resume(self, resume_id: Optional[int]) -> Optional[Resume]:
        if resume_id is not None:
            return self.db.get(Resume, resume_id)
        active = self.db.scalars(select(Resume).where(Resume.is_active == 1)).first()
        if active:
            return active
        return self.db.scalars(select(Resume).order_by(desc(Resume.created_at))).first()

    def get_skill_gap_and_roadmap(self, resume_id: Optional[int] = None) -> Dict[str, Any]:
        resume = self._resolve_resume(resume_id)
        if not resume:
            return {
                "resume_id": None,
                "resume_name": None,
                "current_skills": [],
                "jobs_analyzed": 0,
                "top_missing_mandatory": [],
                "top_missing_preferred": [],
                "roadmap": [],
                "note": "Upload a resume to generate personalized skill-gap analysis and learning roadmap.",
            }

        profile = self.profile_service.get_or_build_profile(resume)
        current_skills = json.loads(profile.technical_skills_json or "[]")

        evals = list(
            self.db.scalars(
                select(DiscoveredJobEvaluation).where(
                    DiscoveredJobEvaluation.resume_id == resume.id
                )
            ).all()
        )
        mand_counter: Counter[str] = Counter()
        pref_counter: Counter[str] = Counter()
        for ev in evals:
            for s in json.loads(ev.missing_mandatory_skills_json or "[]"):
                mand_counter[s] += 1
            for s in json.loads(ev.missing_preferred_skills_json or "[]"):
                pref_counter[s] += 1

        top_mand = [{"skill": k, "demand_count": v, "priority": "High"} for k, v in mand_counter.most_common(10)]
        top_pref = [{"skill": k, "demand_count": v, "priority": "Medium"} for k, v in pref_counter.most_common(10)]

        # Build a realistic phased learning roadmap strictly from real observed gaps
        roadmap = []
        if top_mand:
            roadmap.append(
                {
                    "phase": "Phase 1 (Weeks 1–3)",
                    "focus": "Core Mandatory Skill Gaps",
                    "skills": [item["skill"] for item in top_mand[:3]],
                    "actions": [
                        f"Build a small production-style feature demonstrating {item['skill']} and document measurable results."
                        for item in top_mand[:3]
                    ],
                }
            )
        if len(top_mand) > 3:
            roadmap.append(
                {
                    "phase": "Phase 2 (Weeks 4–6)",
                    "focus": "Secondary Required Skills",
                    "skills": [item["skill"] for item in top_mand[3:6]],
                    "actions": [
                        f"Add automated tests and clear architecture notes using {item['skill']} in your portfolio repo."
                        for item in top_mand[3:6]
                    ],
                }
            )
        if top_pref:
            roadmap.append(
                {
                    "phase": "Phase 3 (Weeks 7–9)",
                    "focus": "Differentiating Preferred Skills",
                    "skills": [item["skill"] for item in top_pref[:3]],
                    "actions": [
                        f"Gain working familiarity with {item['skill']} to stand out against competing applicants."
                        for item in top_pref[:3]
                    ],
                }
            )

        return {
            "resume_id": resume.id,
            "resume_name": resume.display_name or resume.filename,
            "current_skills": current_skills,
            "jobs_analyzed": len(evals),
            "top_missing_mandatory": top_mand,
            "top_missing_preferred": top_pref,
            "roadmap": roadmap,
            "note": (
                "Generated deterministically from actual skill gaps across your evaluated jobs."
                if evals
                else "Run Job Discovery to evaluate jobs against this resume and populate real skill-gap demand counts."
            ),
        }

    def get_company_intelligence(self) -> List[Dict[str, Any]]:
        jobs = list(
            self.db.scalars(
                select(DiscoveredJob).where(DiscoveredJob.job_status == "active")
            ).all()
        )
        apps = list(self.db.scalars(select(JobApplication)).all())
        app_by_company: Dict[str, List[str]] = defaultdict(list)
        for a in apps:
            app_by_company[a.company_name.strip().lower()].append(a.status)

        grouped: Dict[str, List[DiscoveredJob]] = defaultdict(list)
        for j in jobs:
            grouped[j.company_name.strip()].append(j)

        results = []
        for comp, comp_jobs in grouped.items():
            locs = sorted({j.location for j in comp_jobs if j.location})
            modes = dict(Counter(j.work_mode for j in comp_jobs))
            categories = dict(Counter(getattr(j, "job_category", "Software Engineering") for j in comp_jobs))
            skill_counts: Counter[str] = Counter()
            for j in comp_jobs:
                for sk in extract_canonical_skills(f"{j.title} {j.description}"):
                    skill_counts[sk] += 1
            platforms = sorted({j.platform for j in comp_jobs})
            statuses = app_by_company.get(comp.lower(), [])
            disclosed_salaries = [j.salary_text for j in comp_jobs if j.salary_text]
            results.append(
                {
                    "company_name": comp,
                    "open_roles_count": len(comp_jobs),
                    "locations": locs[:6],
                    "work_modes": modes,
                    "categories": categories,
                    "top_skills": [k for k, _ in skill_counts.most_common(8)],
                    "platforms": platforms,
                    "disclosed_salaries": disclosed_salaries[:4],
                    "application_statuses": statuses,
                    "sample_roles": [
                        {"id": j.id, "title": j.title, "location": j.location, "job_url": j.job_url}
                        for j in comp_jobs[:4]
                    ],
                }
            )

        results.sort(key=lambda c: (-c["open_roles_count"], c["company_name"].lower()))
        return results

    def get_salary_intelligence(self) -> Dict[str, Any]:
        jobs = list(
            self.db.scalars(
                select(DiscoveredJob).where(DiscoveredJob.job_status == "active")
            ).all()
        )
        fx = currency_service.get_rates_snapshot()
        by_category: Dict[str, List[float]] = defaultdict(list)
        by_region: Dict[str, List[float]] = defaultdict(list)
        disclosed_count = 0

        for j in jobs:
            if j.salary_min is None and j.salary_max is None:
                continue
            sal_info = currency_service.build_salary_display(
                salary_min=j.salary_min,
                salary_max=j.salary_max,
                salary_currency=j.salary_currency,
                salary_text=j.salary_text,
                search_mode="india" if j.region_scope == "india" else "global",
            )
            inr_min = sal_info["annual_inr_min"]
            inr_max = sal_info["annual_inr_max"]
            midpoint_inr = (
                (inr_min + inr_max) / 2.0
                if (inr_min and inr_max)
                else (inr_min or inr_max)
            )
            if midpoint_inr:
                disclosed_count += 1
                lpa = round(midpoint_inr / 100000.0, 1)
                by_category[getattr(j, "job_category", "Software Engineering")].append(lpa)
                by_region["India" if j.region_scope == "india" else "Global"].append(lpa)

        cat_summary = [
            {
                "category": cat,
                "sample_count": len(vals),
                "min_lpa": round(min(vals), 1),
                "avg_lpa": round(sum(vals) / len(vals), 1),
                "max_lpa": round(max(vals), 1),
            }
            for cat, vals in sorted(by_category.items())
        ]
        region_summary = [
            {
                "region": reg,
                "sample_count": len(vals),
                "min_lpa": round(min(vals), 1),
                "avg_lpa": round(sum(vals) / len(vals), 1),
                "max_lpa": round(max(vals), 1),
            }
            for reg, vals in sorted(by_region.items())
        ]

        return {
            "total_jobs": len(jobs),
            "jobs_with_disclosed_salary": disclosed_count,
            "fx_available": fx["available"],
            "fx_provider": fx["provider"],
            "fx_rate_date": fx["rate_date"],
            "by_category_lpa": cat_summary,
            "by_region_lpa": region_summary,
            "disclaimer": (
                "Derived strictly from disclosed salaries in your stored job listings. "
                "Roles without disclosed salaries are excluded rather than estimated."
            ),
        }

    def get_market_trends(self) -> Dict[str, Any]:
        jobs = list(self.db.scalars(select(DiscoveredJob)).all())
        active = [j for j in jobs if getattr(j, "job_status", "active") == "active"]
        expired = [j for j in jobs if getattr(j, "job_status", "active") != "active"]
        now = datetime.now(timezone.utc)

        skill_counter: Counter[str] = Counter()
        cat_counter: Counter[str] = Counter()
        mode_counter: Counter[str] = Counter()
        region_counter: Counter[str] = Counter()
        platform_counter: Counter[str] = Counter()
        freshness = {"last_24h": 0, "last_3d": 0, "last_7d": 0, "last_30d": 0, "older_or_undated": 0}

        for j in active:
            cat_counter[getattr(j, "job_category", "Software Engineering")] += 1
            mode_counter[j.work_mode] += 1
            region_counter["India" if j.region_scope == "india" else "Global"] += 1
            platform_counter[j.platform] += 1
            for sk in extract_canonical_skills(f"{j.title} {j.description}"):
                skill_counter[sk] += 1

            if j.posted_at:
                dt = j.posted_at if j.posted_at.tzinfo else j.posted_at.replace(tzinfo=timezone.utc)
                age = now - dt
                if age <= timedelta(hours=24):
                    freshness["last_24h"] += 1
                elif age <= timedelta(days=3):
                    freshness["last_3d"] += 1
                elif age <= timedelta(days=7):
                    freshness["last_7d"] += 1
                elif age <= timedelta(days=30):
                    freshness["last_30d"] += 1
                else:
                    freshness["older_or_undated"] += 1
            else:
                freshness["older_or_undated"] += 1

        return {
            "active_jobs": len(active),
            "expired_or_inactive_jobs": len(expired),
            "top_in_demand_skills": [
                {"skill": k, "count": v} for k, v in skill_counter.most_common(15)
            ],
            "by_category": dict(cat_counter.most_common()),
            "by_work_mode": dict(mode_counter),
            "by_region": dict(region_counter),
            "by_platform": dict(platform_counter),
            "posting_freshness": freshness,
        }

    def get_career_transitions(self, resume_id: Optional[int] = None) -> List[Dict[str, Any]]:
        resume = self._resolve_resume(resume_id)
        if not resume:
            return []
        profile = self.profile_service.get_or_build_profile(resume)
        cand_skills = set(json.loads(profile.technical_skills_json or "[]"))

        transitions = []
        for role_name, req_skills, _min_hits in ROLE_ARCHETYPES:
            matched = sorted(cand_skills.intersection(req_skills))
            missing = sorted(req_skills - cand_skills)
            readiness = round((len(matched) / len(req_skills)) * 100.0, 1) if req_skills else 0.0
            transitions.append(
                {
                    "target_role": role_name,
                    "readiness_pct": readiness,
                    "matched_skills": matched,
                    "skills_to_acquire": missing,
                    "feasibility": (
                        "Immediate Fit"
                        if readiness >= 70
                        else "Near-Term Transition"
                        if readiness >= 40
                        else "Longer-Term Pivot"
                    ),
                }
            )
        transitions.sort(key=lambda t: t["readiness_pct"], reverse=True)
        return transitions

    def get_progress_analytics(self) -> Dict[str, Any]:
        resumes = list(self.db.scalars(select(Resume).options(joinedload(Resume.analyses))).unique().all())
        apps = list(self.db.scalars(select(JobApplication)).all())
        jobs_count = len(list(self.db.scalars(select(DiscoveredJob).where(DiscoveredJob.job_status == "active")).all()))
        scores = [
            sorted(r.analyses, key=lambda a: a.created_at, reverse=True)[0].overall_score
            for r in resumes
            if r.analyses
        ]
        by_status = dict(Counter(a.status for a in apps))
        return {
            "total_resumes": len(resumes),
            "analyzed_resumes": len(scores),
            "avg_resume_quality_score": round(sum(scores) / len(scores), 1) if scores else None,
            "active_discovered_jobs": jobs_count,
            "total_applications": len(apps),
            "applications_by_status": by_status,
            "response_rate_pct": (
                round(
                    (
                        sum(1 for a in apps if a.status in {"Assessment", "Interview", "Offer Received"})
                        / max(1, sum(1 for a in apps if a.status in {"Applied", "Assessment", "Interview", "Rejected", "Offer Received"}))
                    )
                    * 100.0,
                    1,
                )
                if any(a.status in {"Applied", "Assessment", "Interview", "Rejected", "Offer Received"} for a in apps)
                else 0.0
            ),
        }
