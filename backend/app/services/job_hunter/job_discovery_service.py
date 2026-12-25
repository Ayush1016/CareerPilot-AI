import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload
from app.db.models import (
    DiscoveredJob,
    DiscoveredJobEvaluation,
    JobApplication,
    Resume,
    ResumeProfile,
)
from app.schemas.job_hunter import (
    DiscoveredJobResponse,
    DiscoverJobsRequest,
    DiscoverJobsSummaryResponse,
    JobEvaluationResponse,
    JobHunterDashboardResponse,
    ManualJobAddRequest,
    ResumeProfileResponse,
    SourceAttributionItem,
)
from app.services.intelligence.source_adapters import (
    AdapterFetchOutcome,
    get_enabled_boards,
)
from app.services.job_hunter.currency_service import currency_service
from app.services.job_hunter.job_deduplication_service import JobDeduplicationService
from app.services.job_hunter.job_matching_service import JobMatchingService, SCORING_VERSION
from app.services.job_hunter.job_normalization_service import (
    JobNormalizationService,
    location_matches_global_country,
    location_matches_india_city,
)
from app.services.job_hunter.job_source_service import JobSourceService
from app.services.job_hunter.resume_profile_service import ResumeProfileService
from app.services.job_hunter.taxonomy import is_unrelated_non_tech_title


def _loads(raw: Optional[str]) -> list:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except Exception:
        return []


def serialize_resume_profile(profile: ResumeProfile, filename: str) -> ResumeProfileResponse:
    return ResumeProfileResponse(
        resume_id=profile.resume_id,
        resume_filename=filename,
        candidate_name=profile.candidate_name,
        email=profile.email,
        phone=profile.phone,
        location=profile.location,
        years_of_experience=profile.years_of_experience,
        full_time_months=getattr(profile, "full_time_months", 0) or 0,
        internship_months=getattr(profile, "internship_months", 0) or 0,
        total_verified_months=getattr(profile, "total_verified_months", 0) or 0,
        overlap_months_deducted=getattr(profile, "overlap_months_deducted", 0) or 0,
        verification_status=getattr(profile, "verification_status", "Not Verified") or "Not Verified",
        confidence_label=getattr(profile, "confidence_label", "Unverified") or "Unverified",
        experience_display=getattr(profile, "experience_display", "Experience not verified")
        or "Experience not verified",
        user_edited_experience=bool(getattr(profile, "user_edited_experience", 0)),
        employment_records=_loads(getattr(profile, "employment_records_json", "[]")),
        calculation_details=_loads(getattr(profile, "calculation_details_json", "[]")),
        seniority_level=profile.seniority_level,
        education_level=profile.education_level,
        technical_skills=_loads(profile.technical_skills_json),
        inferred_titles=_loads(profile.inferred_titles_json),
        education=_loads(profile.education_json),
        experience=_loads(profile.experience_json),
        projects=_loads(profile.projects_json),
        updated_at=profile.updated_at,
    )


def serialize_evaluation(ev: DiscoveredJobEvaluation) -> JobEvaluationResponse:
    return JobEvaluationResponse(
        id=ev.id,
        resume_id=ev.resume_id,
        job_id=ev.job_id,
        overall_match_pct=round(ev.overall_match_pct, 1),
        skills_match_pct=round(ev.skills_match_pct, 1),
        experience_compatibility_pct=round(ev.experience_compatibility_pct, 1),
        education_compatibility_pct=round(ev.education_compatibility_pct, 1),
        responsibilities_match_pct=round(ev.responsibilities_match_pct, 1),
        keyword_coverage_pct=round(ev.keyword_coverage_pct, 1),
        weight_breakdown=_loads(ev.weight_breakdown_json),
        matching_skills=_loads(ev.matching_skills_json),
        missing_mandatory_skills=_loads(ev.missing_mandatory_skills_json),
        missing_preferred_skills=_loads(ev.missing_preferred_skills_json),
        experience_comparison=ev.experience_comparison,
        location_compatibility=getattr(ev, "location_compatibility", "Compatible") or "Compatible",
        salary_compatibility=getattr(ev, "salary_compatibility", "Not specified") or "Not specified",
        score_reasons=_loads(getattr(ev, "score_reasons_json", "[]")),
        responsibilities_comparison=ev.responsibilities_comparison,
        relevant_projects=_loads(ev.relevant_projects_json),
        suitability_explanation=ev.suitability_explanation,
        recommended_improvements=_loads(ev.recommended_improvements_json),
        existing_keywords=_loads(ev.existing_keywords_json),
        missing_keywords_intel=_loads(ev.missing_keywords_intel_json),
        recommended_keywords=_loads(ev.recommended_keywords_json),
        scoring_method=ev.scoring_method,
        evaluated_at=ev.evaluated_at,
    )


def serialize_discovered_job(
    job: DiscoveredJob,
    resume_id: Optional[int] = None,
    tracker_map: Optional[Dict[int, str]] = None,
    search_mode: str = "india",
    preferred_currency: Optional[str] = None,
) -> DiscoveredJobResponse:
    ev_obj: Optional[DiscoveredJobEvaluation] = None
    if job.evaluations:
        if resume_id is not None:
            ev_obj = next((e for e in job.evaluations if e.resume_id == resume_id), None)
        if ev_obj is None:
            ev_obj = sorted(job.evaluations, key=lambda e: e.evaluated_at, reverse=True)[0]

    desc_text = job.description or ""
    preview = desc_text[:260] + ("..." if len(desc_text) > 260 else "")
    tracker_status = tracker_map.get(job.id) if tracker_map else None

    sal_info = currency_service.build_salary_display(
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_text=job.salary_text,
        search_mode=search_mode,
        preferred_currency=preferred_currency,
    )

    attributions = [
        SourceAttributionItem(
            platform=a.platform,
            source_url=a.source_url,
            external_id=a.external_id,
            first_seen_at=a.first_seen_at,
            last_seen_at=a.last_seen_at,
        )
        for a in (getattr(job, "source_attributions", None) or [])
    ]
    if not attributions and job.platform:
        attributions = [
            SourceAttributionItem(
                platform=job.platform,
                source_url=job.job_url or "",
                external_id=job.external_id,
                first_seen_at=job.discovered_at,
                last_seen_at=job.last_seen_at or job.discovered_at,
            )
        ]

    return DiscoveredJobResponse(
        id=job.id,
        job_url=job.job_url,
        canonical_url=job.canonical_url,
        platform=job.platform,
        external_id=job.external_id,
        title=job.title,
        company_name=job.company_name,
        location=job.location,
        country=getattr(job, "country", "Global") or "Global",
        region_scope=getattr(job, "region_scope", "global") or "global",
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        experience_min_years=job.experience_min_years,
        experience_max_years=job.experience_max_years,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_text=job.salary_text,
        salary_display_primary=sal_info["display_primary"],
        salary_display_secondary=sal_info["display_secondary"],
        inr_equivalent_lpa=sal_info["inr_equivalent_lpa"],
        fx_date=sal_info["fx_date"],
        fx_provider=sal_info["fx_provider"],
        description_preview=preview,
        description=desc_text,
        job_category=getattr(job, "job_category", "Software Engineering") or "Software Engineering",
        job_status=getattr(job, "job_status", "active") or "active",
        scam_risk_level=getattr(job, "scam_risk_level", "low") or "low",
        scam_risk_flags=_loads(getattr(job, "scam_risk_flags_json", "[]")),
        posted_at=job.posted_at,
        discovered_at=job.discovered_at,
        first_seen_at=job.discovered_at,
        last_updated_at=getattr(job, "last_updated_at", None),
        last_seen_at=getattr(job, "last_seen_at", None),
        last_verified_at=getattr(job, "last_verified_at", None),
        source_attributions=attributions,
        is_saved=bool(job.is_saved),
        evaluation=serialize_evaluation(ev_obj) if ev_obj else None,
        tracker_status=tracker_status,
    )


class JobDiscoveryService:
    """
    Region-aware orchestrator for India (Mode A) & Global (Mode B) job discovery,
    FX-normalized salary filtering, relevance ranking, and dashboard shelves.
    """

    def __init__(self, db: Session):
        self.db = db
        self.profile_service = ResumeProfileService(db)
        self.source_service = JobSourceService()
        self.norm_service = JobNormalizationService()
        self.dedup_service = JobDeduplicationService()
        self.matching_service = JobMatchingService(db)

    def _get_resume_or_404(self, resume_id: int) -> Resume:
        stmt = (
            select(Resume)
            .options(joinedload(Resume.analyses))
            .where(Resume.id == resume_id)
        )
        resume = self.db.scalars(stmt).unique().first()
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
        return resume

    def _resolve_default_resume_id(self, resume_id: Optional[int]) -> Optional[int]:
        if resume_id is not None:
            return resume_id
        active_r = self.db.scalars(select(Resume).where(Resume.is_active == 1)).first()
        if active_r:
            return active_r.id
        latest_r = self.db.scalars(select(Resume).order_by(desc(Resume.created_at))).first()
        return latest_r.id if latest_r else None

    def _get_tracker_status_map(self) -> Dict[int, str]:
        rows = self.db.execute(
            select(JobApplication.discovered_job_id, JobApplication.status).where(
                JobApplication.discovered_job_id.is_not(None)
            )
        ).all()
        return {int(r[0]): str(r[1]) for r in rows if r[0] is not None}

    def _get_company_boards_map(self) -> Dict[str, List[str]]:
        return {
            "greenhouse": get_enabled_boards(self.db, "greenhouse"),
            "lever": get_enabled_boards(self.db, "lever"),
            "ashby": get_enabled_boards(self.db, "ashby"),
        }

    async def discover_for_resume(
        self, req: DiscoverJobsRequest
    ) -> DiscoverJobsSummaryResponse:
        resume = self._get_resume_or_404(req.resume_id)
        profile = self.profile_service.get_or_build_profile(resume, force_rebuild=True)

        inferred_titles = _loads(profile.inferred_titles_json)
        skills = _loads(profile.technical_skills_json)
        search_titles = [r.strip() for r in req.custom_roles if r.strip()] or inferred_titles
        boards_map = self._get_company_boards_map()

        raw_jobs, queried_sources, warnings = await self.source_service.fetch_from_sources(
            search_titles=search_titles,
            resume_skills=skills,
            search_mode=req.search_mode,
            country=req.country,
            city=req.city,
            location_hint=req.location_hint or req.city or profile.location,
            requested_sources=req.sources,
            max_per_source=req.max_per_source,
            company_boards=boards_map,
        )

        newly_stored, duplicates_skipped, _updated_count, touched_jobs, _source_metrics = (
            self._ingest_and_evaluate_batch_detailed(
                raw_jobs=raw_jobs,
                resume=resume,
                profile=profile,
                preferred_region=req.search_mode,
            )
        )

        tracker_map = self._get_tracker_status_map()
        serialized = [
            serialize_discovered_job(
                j,
                resume_id=resume.id,
                tracker_map=tracker_map,
                search_mode=req.search_mode,
            )
            for j in touched_jobs
        ]
        serialized.sort(
            key=lambda item: (
                item.evaluation.overall_match_pct if item.evaluation else 0.0,
                item.posted_at or item.discovered_at,
            ),
            reverse=True,
        )

        return DiscoverJobsSummaryResponse(
            resume_id=resume.id,
            searched_titles=search_titles,
            sources_queried=queried_sources,
            source_warnings=warnings,
            total_fetched=len(raw_jobs),
            newly_stored=newly_stored,
            duplicates_skipped=duplicates_skipped,
            jobs=serialized,
        )

    async def discover_for_resume_detailed(
        self, req: DiscoverJobsRequest
    ) -> Tuple[DiscoverJobsSummaryResponse, List[AdapterFetchOutcome], Dict[str, Dict[str, int]]]:
        resume = self._get_resume_or_404(req.resume_id)
        profile = self.profile_service.get_or_build_profile(resume, force_rebuild=True)

        inferred_titles = _loads(profile.inferred_titles_json)
        skills = _loads(profile.technical_skills_json)
        search_titles = [r.strip() for r in req.custom_roles if r.strip()] or inferred_titles
        boards_map = self._get_company_boards_map()

        raw_jobs, queried_sources, warnings, outcomes = await self.source_service.fetch_from_sources_detailed(
            search_titles=search_titles,
            resume_skills=skills,
            search_mode=req.search_mode,
            country=req.country,
            city=req.city,
            location_hint=req.location_hint or req.city or profile.location,
            requested_sources=req.sources,
            max_per_source=req.max_per_source,
            company_boards=boards_map,
        )

        newly_stored, duplicates_skipped, _updated_count, touched_jobs, source_metrics = (
            self._ingest_and_evaluate_batch_detailed(
                raw_jobs=raw_jobs,
                resume=resume,
                profile=profile,
                preferred_region=req.search_mode,
            )
        )

        tracker_map = self._get_tracker_status_map()
        serialized = [
            serialize_discovered_job(
                j,
                resume_id=resume.id,
                tracker_map=tracker_map,
                search_mode=req.search_mode,
            )
            for j in touched_jobs
        ]
        serialized.sort(
            key=lambda item: (
                item.evaluation.overall_match_pct if item.evaluation else 0.0,
                item.posted_at or item.discovered_at,
            ),
            reverse=True,
        )

        summary = DiscoverJobsSummaryResponse(
            resume_id=resume.id,
            searched_titles=search_titles,
            sources_queried=queried_sources,
            source_warnings=warnings,
            total_fetched=len(raw_jobs),
            newly_stored=newly_stored,
            duplicates_skipped=duplicates_skipped,
            jobs=serialized,
        )
        return summary, outcomes, source_metrics

    def add_manual_job(self, payload: ManualJobAddRequest) -> DiscoveredJobResponse:
        raw_dict = payload.model_dump()
        normalized = self.norm_service.normalize(raw_dict)
        canonical_url = self.dedup_service.canonicalize_url(normalized["job_url"])
        dedup_hash = self.dedup_service.compute_dedup_hash(normalized)

        existing = self.dedup_service.find_existing(self.db, canonical_url, dedup_hash)
        if existing:
            existing.last_seen_at = datetime.now(timezone.utc)
            if len(normalized["description"]) > len(existing.description or ""):
                existing.description = normalized["description"]
            self.db.commit()
            job = existing
        else:
            job = DiscoveredJob(
                dedup_hash=dedup_hash,
                canonical_url=canonical_url or normalized["job_url"],
                **normalized,
            )
            self.db.add(job)
            self.db.commit()
            self.db.refresh(job)

        resume_id = self._resolve_default_resume_id(payload.resume_id)
        if resume_id is not None:
            resume = self._get_resume_or_404(resume_id)
            profile = self.profile_service.get_or_build_profile(resume)
            self.matching_service.evaluate_and_save(resume, profile, job)

        reloaded = self._load_job_with_evals(job.id)
        mode = "india" if reloaded.region_scope == "india" else "global"
        return serialize_discovered_job(
            reloaded,
            resume_id=resume_id,
            tracker_map=self._get_tracker_status_map(),
            search_mode=mode,
        )

    def evaluate_all_jobs_for_resume(
        self, resume_id: int, force_recompute: bool = False
    ) -> int:
        resume = self._get_resume_or_404(resume_id)
        profile = self.profile_service.get_or_build_profile(resume)
        jobs = list(
            self.db.scalars(
                select(DiscoveredJob).options(joinedload(DiscoveredJob.evaluations))
            ).unique().all()
        )
        evaluated_count = 0
        for job in jobs:
            ev_for_resume = next((e for e in job.evaluations if e.resume_id == resume.id), None)
            stale = ev_for_resume is not None and ev_for_resume.scoring_method != SCORING_VERSION
            if force_recompute or ev_for_resume is None or stale:
                self.matching_service.evaluate_and_save(resume, profile, job)
                evaluated_count += 1
        return evaluated_count

    def search_jobs(
        self,
        resume_id: Optional[int] = None,
        search_mode: str = "india",
        country: Optional[str] = None,
        city: Optional[str] = None,
        currency: Optional[str] = None,
        posted_within: Optional[str] = None,
        location: Optional[str] = None,
        work_mode: Optional[str] = None,
        experience_min: Optional[float] = None,
        experience_max: Optional[float] = None,
        salary_min: Optional[float] = None,
        salary_min_lpa: Optional[float] = None,
        salary_min_monthly_inr: Optional[float] = None,
        company: Optional[str] = None,
        employment_type: Optional[str] = None,
        role_query: Optional[str] = None,
        platform: Optional[str] = None,
        min_match_score: Optional[float] = None,
        saved_only: bool = False,
        include_unrelated: bool = False,
        sort_by: str = "match_score",
    ) -> List[DiscoveredJobResponse]:
        resolved_resume_id = self._resolve_default_resume_id(resume_id)
        if resolved_resume_id is not None:
            self.evaluate_all_jobs_for_resume(resolved_resume_id)

        stmt = (
            select(DiscoveredJob)
            .options(
                joinedload(DiscoveredJob.evaluations),
                joinedload(DiscoveredJob.source_attributions),
            )
            .order_by(desc(DiscoveredJob.posted_at), desc(DiscoveredJob.discovered_at))
        )
        all_jobs = list(self.db.scalars(stmt).unique().all())
        now_utc = datetime.now(timezone.utc)

        window_map = {
            "24h": timedelta(hours=24),
            "3d": timedelta(days=3),
            "7d": timedelta(days=7),
            "30d": timedelta(days=30),
        }
        cutoff = now_utc - window_map[posted_within] if posted_within in window_map else None
        discovered_cutoff = (
            now_utc - timedelta(days=2) if posted_within == "recently_discovered" else None
        )

        mode = "global" if (search_mode or "").lower() == "global" else "india"
        tracker_map = self._get_tracker_status_map()
        filtered: List[DiscoveredJobResponse] = []

        for j in all_jobs:
            if not include_unrelated and is_unrelated_non_tech_title(j.title):
                continue

            if saved_only and not j.is_saved:
                continue

            # Region Mode Enforcement: Mode A (India) vs Mode B (Global)
            if mode == "india":
                if not location_matches_india_city(j.location or "", j.work_mode or "", city):
                    continue
            else:
                if not location_matches_global_country(j.location or "", country, city):
                    continue

            if cutoff is not None:
                if j.posted_at is None:
                    continue
                j_posted = j.posted_at if j.posted_at.tzinfo else j.posted_at.replace(tzinfo=timezone.utc)
                if j_posted < cutoff:
                    continue
            if discovered_cutoff is not None:
                j_disc = (
                    j.discovered_at
                    if j.discovered_at.tzinfo
                    else j.discovered_at.replace(tzinfo=timezone.utc)
                )
                if j_disc < discovered_cutoff:
                    continue

            if location and location.strip().lower() not in (j.location or "").lower():
                continue
            if work_mode and work_mode.lower() not in {"all", ""} and j.work_mode.lower() != work_mode.lower():
                continue
            if company and company.strip().lower() not in (j.company_name or "").lower():
                continue
            if employment_type and employment_type.lower() not in {"all", ""}:
                if employment_type.lower() not in (j.employment_type or "").lower():
                    continue
            if platform and platform.lower() not in {"all", ""}:
                if j.platform.lower() != platform.lower():
                    continue
            if role_query:
                rq = role_query.strip().lower()
                if rq not in j.title.lower() and rq not in (j.description or "")[:600].lower():
                    continue
            if experience_min is not None and j.experience_max_years is not None:
                if j.experience_max_years < experience_min:
                    continue
            if experience_max is not None and j.experience_min_years is not None:
                if j.experience_min_years > experience_max:
                    continue

            serialized = serialize_discovered_job(
                j,
                resume_id=resolved_resume_id,
                tracker_map=tracker_map,
                search_mode=mode,
                preferred_currency=currency,
            )

            # Salary filters (LPA, monthly INR, or raw salary_min)
            sal_info = currency_service.build_salary_display(
                salary_min=j.salary_min,
                salary_max=j.salary_max,
                salary_currency=j.salary_currency,
                salary_text=j.salary_text,
                search_mode=mode,
                preferred_currency=currency,
            )
            annual_inr = sal_info["annual_inr_max"] or sal_info["annual_inr_min"]

            if salary_min_lpa is not None and salary_min_lpa > 0:
                if annual_inr is None or annual_inr < (salary_min_lpa * 100000.0):
                    continue
            if salary_min_monthly_inr is not None and salary_min_monthly_inr > 0:
                if annual_inr is None or annual_inr < (salary_min_monthly_inr * 12.0):
                    continue
            if salary_min is not None and salary_min > 0:
                effective_sal = j.salary_max or j.salary_min
                if effective_sal is None or effective_sal < salary_min:
                    continue

            score = serialized.evaluation.overall_match_pct if serialized.evaluation else 0.0
            if min_match_score is not None and score < min_match_score:
                continue

            filtered.append(serialized)

        def _utc(dt: Optional[datetime]) -> datetime:
            if dt is None:
                return datetime(1970, 1, 1, tzinfo=timezone.utc)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

        if sort_by == "posted_at":
            filtered.sort(
                key=lambda x: (1 if x.posted_at else 0, _utc(x.posted_at), _utc(x.discovered_at)),
                reverse=True,
            )
        elif sort_by == "experience":
            filtered.sort(
                key=lambda x: (
                    x.experience_min_years if x.experience_min_years is not None else 99.0,
                    -(x.evaluation.overall_match_pct if x.evaluation else 0.0),
                )
            )
        else:
            # Default: rank by candidate suitability (match_score) then recency
            filtered.sort(
                key=lambda x: (
                    x.evaluation.overall_match_pct if x.evaluation else -1.0,
                    _utc(x.posted_at),
                ),
                reverse=True,
            )

        return filtered

    def toggle_save_job(self, job_id: int, saved: bool) -> DiscoveredJob:
        job = self.db.get(DiscoveredJob, job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        job.is_saved = 1 if saved else 0
        self.db.commit()
        return self._load_job_with_evals(job_id)

    def build_hunter_dashboard(
        self,
        resume_id: Optional[int] = None,
        search_mode: str = "india",
    ) -> JobHunterDashboardResponse:
        resolved_id = self._resolve_default_resume_id(resume_id)

        profile_resp: Optional[ResumeProfileResponse] = None
        if resolved_id is not None:
            resume = self._get_resume_or_404(resolved_id)
            profile = self.profile_service.get_or_build_profile(resume)
            profile_resp = serialize_resume_profile(profile, resume.display_name or resume.filename)

        all_jobs = self.search_jobs(
            resume_id=resolved_id,
            search_mode=search_mode,
            sort_by="posted_at",
        )
        by_match = sorted(
            all_jobs,
            key=lambda j: j.evaluation.overall_match_pct if j.evaluation else -1.0,
            reverse=True,
        )

        now_utc = datetime.now(timezone.utc)
        cutoff_24h = now_utc - timedelta(hours=24)

        last_24h = [
            j
            for j in all_jobs
            if j.posted_at is not None
            and (j.posted_at if j.posted_at.tzinfo else j.posted_at.replace(tzinfo=timezone.utc))
            >= cutoff_24h
        ]
        high_80 = [
            j
            for j in by_match
            if j.evaluation and j.evaluation.overall_match_pct >= 75.0
        ]
        needs_imp = [
            j
            for j in by_match
            if j.evaluation
            and 40.0 <= j.evaluation.overall_match_pct < 75.0
            and (
                len(j.evaluation.missing_mandatory_skills) > 0
                or len(j.evaluation.recommended_keywords) > 0
            )
        ]
        saved_jobs = [j for j in by_match if j.is_saved]

        apps = list(self.db.scalars(select(JobApplication)).all())
        progress: Dict[str, int] = {}
        applied_count = 0
        for a in apps:
            progress[a.status] = progress.get(a.status, 0) + 1
            if a.status in {"Applied", "Assessment", "Interview", "Interviewing", "Offer Received", "Offer"}:
                applied_count += 1

        return JobHunterDashboardResponse(
            active_resume_id=resolved_id,
            resume_profile=profile_resp,
            total_discovered=len(all_jobs),
            posted_last_24h_count=len(last_24h),
            high_match_80_plus_count=len(high_80),
            needs_improvement_count=len(needs_imp),
            saved_jobs_count=len(saved_jobs),
            applied_jobs_count=applied_count,
            latest_discovered_jobs=all_jobs[:12],
            highest_matching_jobs=by_match[:12],
            posted_last_24h_jobs=last_24h[:12],
            high_compatibility_jobs=high_80[:12],
            needs_improvement_jobs=needs_imp[:12],
            saved_jobs=saved_jobs[:12],
            applied_jobs_progress=progress,
            sources_status=self.source_service.get_sources_status(
                company_boards=self._get_company_boards_map()
            ),
        )

    def _load_job_with_evals(self, job_id: int) -> DiscoveredJob:
        stmt = (
            select(DiscoveredJob)
            .options(
                joinedload(DiscoveredJob.evaluations),
                joinedload(DiscoveredJob.source_attributions),
            )
            .where(DiscoveredJob.id == job_id)
        )
        job = self.db.scalars(stmt).unique().first()
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return job

    def _ingest_and_evaluate_batch(
        self,
        raw_jobs: List[Dict[str, Any]],
        resume: Resume,
        profile: ResumeProfile,
        preferred_region: str = "india",
    ) -> Tuple[int, int, List[DiscoveredJob]]:
        newly_stored, duplicates_skipped, _updated, loaded, _metrics = (
            self._ingest_and_evaluate_batch_detailed(
                raw_jobs=raw_jobs,
                resume=resume,
                profile=profile,
                preferred_region=preferred_region,
            )
        )
        return newly_stored, duplicates_skipped, loaded

    def _ingest_and_evaluate_batch_detailed(
        self,
        raw_jobs: List[Dict[str, Any]],
        resume: Resume,
        profile: ResumeProfile,
        preferred_region: str = "india",
    ) -> Tuple[int, int, int, List[DiscoveredJob], Dict[str, Dict[str, int]]]:
        newly_stored = 0
        duplicates_skipped = 0
        updated_count = 0
        seen_hashes_in_batch: set[str] = set()
        touched_ids: List[int] = []
        source_metrics: Dict[str, Dict[str, int]] = {}
        now = datetime.now(timezone.utc)

        def _bucket(platform: str) -> Dict[str, int]:
            key = (platform or "unknown").lower().replace(" ", "_")
            if key not in source_metrics:
                source_metrics[key] = {"new": 0, "updated": 0, "duplicates": 0}
            return source_metrics[key]

        for raw in raw_jobs:
            normalized = self.norm_service.normalize(raw)
            if not normalized["job_url"] or len(normalized["description"]) < 20:
                continue
            if is_unrelated_non_tech_title(normalized["title"]):
                continue

            canonical_url = self.dedup_service.canonicalize_url(normalized["job_url"])
            dedup_hash = self.dedup_service.compute_dedup_hash(normalized)
            content_hash = self.dedup_service.compute_content_hash(normalized)
            bucket = _bucket(normalized["platform"])

            if dedup_hash in seen_hashes_in_batch:
                duplicates_skipped += 1
                bucket["duplicates"] += 1
                existing_in_db = self.dedup_service.find_existing(self.db, canonical_url, dedup_hash)
                if existing_in_db:
                    self.dedup_service.upsert_source_attribution(
                        self.db,
                        job_id=existing_in_db.id,
                        platform=normalized["platform"],
                        source_url=normalized["job_url"],
                        external_id=normalized.get("external_id"),
                    )
                    self.db.commit()
                continue
            seen_hashes_in_batch.add(dedup_hash)

            existing = self.dedup_service.find_existing(self.db, canonical_url, dedup_hash)
            if existing:
                duplicates_skipped += 1
                bucket["duplicates"] += 1
                existing.last_seen_at = now
                existing.last_verified_at = now
                existing.job_status = "active"

                # Detect genuine content updates without overwriting original posted_at
                if existing.content_hash != content_hash:
                    existing.content_hash = content_hash
                    existing.last_updated_at = now
                    updated_count += 1
                    bucket["updated"] += 1
                    if len(normalized["description"]) >= len(existing.description or ""):
                        existing.description = normalized["description"]

                if existing.posted_at is None and normalized.get("posted_at") is not None:
                    existing.posted_at = normalized["posted_at"]

                existing.country = normalized["country"]
                existing.region_scope = normalized["region_scope"]
                if normalized.get("salary_min") is not None or normalized.get("salary_max") is not None:
                    existing.salary_min = normalized["salary_min"]
                    existing.salary_max = normalized["salary_max"]
                    existing.salary_currency = normalized["salary_currency"]
                    existing.salary_text = normalized["salary_text"]

                self.dedup_service.upsert_source_attribution(
                    self.db,
                    job_id=existing.id,
                    platform=normalized["platform"],
                    source_url=normalized["job_url"],
                    external_id=normalized.get("external_id"),
                )
                self.db.commit()
                job_obj = existing
            else:
                job_obj = DiscoveredJob(
                    dedup_hash=dedup_hash,
                    canonical_url=canonical_url or normalized["job_url"],
                    content_hash=content_hash,
                    last_verified_at=now,
                    **normalized,
                )
                self.db.add(job_obj)
                self.db.commit()
                self.db.refresh(job_obj)
                self.dedup_service.upsert_source_attribution(
                    self.db,
                    job_id=job_obj.id,
                    platform=normalized["platform"],
                    source_url=normalized["job_url"],
                    external_id=normalized.get("external_id"),
                )
                self.db.commit()
                newly_stored += 1
                bucket["new"] += 1

            self.matching_service.evaluate_and_save(
                resume, profile, job_obj, preferred_region=preferred_region
            )
            touched_ids.append(job_obj.id)

        loaded = [self._load_job_with_evals(jid) for jid in touched_ids]
        return newly_stored, duplicates_skipped, updated_count, loaded, source_metrics
