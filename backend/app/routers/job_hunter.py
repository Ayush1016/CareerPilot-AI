from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.models import DiscoveredJob, Resume
from app.routers.serializers import serialize_application
from app.schemas.job_hunter import (
    ApplicationPackageResponse,
    AuthorizeAutoSubmitRequest,
    DiscoveredJobResponse,
    DiscoverJobsRequest,
    DiscoverJobsSummaryResponse,
    GenerateTailoredResumeRequest,
    JobEvaluationResponse,
    JobHunterDashboardResponse,
    JobSourceStatusItem,
    ManualJobAddRequest,
    PrepareApplicationRequest,
    ResumeProfileResponse,
    TailoredResumeResponse,
    UpdateExperienceProfileRequest,
)
from app.schemas.models import JobApplicationResponse, SmartTrackerStatus
from app.services.job_hunter.application_preparation_service import ApplicationPreparationService
from app.services.job_hunter.application_tracking_service import ApplicationTrackingService
from app.services.job_hunter.currency_service import currency_service
from app.services.job_hunter.job_discovery_service import (
    JobDiscoveryService,
    serialize_discovered_job,
    serialize_evaluation,
    serialize_resume_profile,
)
from app.services.job_hunter.job_matching_service import JobMatchingService
from app.services.job_hunter.job_source_service import JobSourceService
from app.services.job_hunter.resume_profile_service import ResumeProfileService
from app.services.job_hunter.resume_tailoring_service import (
    ResumeTailoringService,
    serialize_tailored_resume,
)

router = APIRouter(prefix="/api/job-hunter", tags=["Autonomous AI Job Hunter"])


class SaveJobToggleRequest(BaseModel):
    saved: bool


class TrackDiscoveredJobRequest(BaseModel):
    status: SmartTrackerStatus = "Shortlisted"
    resume_id: Optional[int] = None
    tailored_resume_id: Optional[int] = None
    notes: Optional[str] = None


@router.get("/sources", response_model=List[JobSourceStatusItem])
def list_job_sources(db: Session = Depends(get_db)):
    from app.services.intelligence.source_adapters import get_enabled_boards
    boards_map = {
        "greenhouse": get_enabled_boards(db, "greenhouse"),
        "lever": get_enabled_boards(db, "lever"),
        "ashby": get_enabled_boards(db, "ashby"),
    }
    return JobSourceService().get_sources_status(company_boards=boards_map)


@router.get("/fx-rates")
def get_live_fx_rates():
    return currency_service.get_rates_snapshot()


@router.get("/profile/{resume_id}", response_model=ResumeProfileResponse)
def get_resume_job_profile(resume_id: int, db: Session = Depends(get_db)):
    resume = db.get(Resume, resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    profile = ResumeProfileService(db).get_or_build_profile(resume, force_rebuild=True)
    return serialize_resume_profile(profile, resume.display_name or resume.filename)


@router.put("/profile/{resume_id}/experience", response_model=ResumeProfileResponse)
def update_resume_experience_profile(
    resume_id: int,
    payload: UpdateExperienceProfileRequest,
    db: Session = Depends(get_db),
):
    resume = db.get(Resume, resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    svc = ResumeProfileService(db)
    profile = svc.update_user_experience_profile if hasattr(svc, "update_user_experience_profile") else None
    updated_profile = svc.update_user_experience_records(
        resume_id=resume_id,
        records=[r.model_dump() for r in payload.records],
    )
    # Recompute compatibility evaluations with updated verified experience
    JobDiscoveryService(db).evaluate_all_jobs_for_resume(resume_id, force_recompute=True)
    return serialize_resume_profile(updated_profile, resume.display_name or resume.filename)


@router.post("/profile/{resume_id}/reset-experience", response_model=ResumeProfileResponse)
def reset_resume_experience_profile(
    resume_id: int,
    db: Session = Depends(get_db),
):
    resume = db.get(Resume, resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    profile = ResumeProfileService(db).get_or_build_profile(
        resume, force_rebuild=True, reset_user_edits=True
    )
    JobDiscoveryService(db).evaluate_all_jobs_for_resume(resume_id, force_recompute=True)
    return serialize_resume_profile(profile, resume.display_name or resume.filename)


@router.get("/dashboard", response_model=JobHunterDashboardResponse)
def get_job_hunter_dashboard(
    resume_id: Optional[int] = Query(default=None),
    search_mode: str = Query(default="india", description="india or global"),
    db: Session = Depends(get_db),
):
    return JobDiscoveryService(db).build_hunter_dashboard(
        resume_id=resume_id, search_mode=search_mode
    )


@router.post("/discover", response_model=DiscoverJobsSummaryResponse)
async def discover_jobs_for_resume(
    payload: DiscoverJobsRequest,
    db: Session = Depends(get_db),
):
    return await JobDiscoveryService(db).discover_for_resume(payload)


@router.post("/jobs/manual", response_model=DiscoveredJobResponse, status_code=status.HTTP_201_CREATED)
def import_manual_job(
    payload: ManualJobAddRequest,
    db: Session = Depends(get_db),
):
    return JobDiscoveryService(db).add_manual_job(payload)


@router.get("/jobs", response_model=List[DiscoveredJobResponse])
def search_discovered_jobs(
    resume_id: Optional[int] = Query(default=None),
    search_mode: str = Query(default="india", description="india or global"),
    country: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    currency: Optional[str] = Query(default=None),
    posted_within: Optional[str] = Query(default=None, description="24h, 3d, 7d, 30d, or all"),
    location: Optional[str] = Query(default=None),
    work_mode: Optional[str] = Query(default=None, description="Remote, Hybrid, On-site"),
    experience_min: Optional[float] = Query(default=None),
    experience_max: Optional[float] = Query(default=None),
    salary_min: Optional[float] = Query(default=None),
    salary_min_lpa: Optional[float] = Query(default=None),
    salary_min_monthly_inr: Optional[float] = Query(default=None),
    company: Optional[str] = Query(default=None),
    employment_type: Optional[str] = Query(default=None),
    role_query: Optional[str] = Query(default=None),
    platform: Optional[str] = Query(default=None),
    min_match_score: Optional[float] = Query(default=None, ge=0, le=100),
    saved_only: bool = Query(default=False),
    include_unrelated: bool = Query(default=False),
    sort_by: str = Query(default="match_score", description="match_score, posted_at, or experience"),
    db: Session = Depends(get_db),
):
    return JobDiscoveryService(db).search_jobs(
        resume_id=resume_id,
        search_mode=search_mode,
        country=country,
        city=city,
        currency=currency,
        posted_within=posted_within,
        location=location,
        work_mode=work_mode,
        experience_min=experience_min,
        experience_max=experience_max,
        salary_min=salary_min,
        salary_min_lpa=salary_min_lpa,
        salary_min_monthly_inr=salary_min_monthly_inr,
        company=company,
        employment_type=employment_type,
        role_query=role_query,
        platform=platform,
        min_match_score=min_match_score,
        saved_only=saved_only,
        include_unrelated=include_unrelated,
        sort_by=sort_by,
    )


@router.get("/jobs/{job_id}", response_model=DiscoveredJobResponse)
def get_discovered_job_detail(
    job_id: int,
    resume_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    service = JobDiscoveryService(db)
    if resume_id is not None:
        resume = db.get(Resume, resume_id)
        job = db.get(DiscoveredJob, job_id)
        if resume and job:
            profile = ResumeProfileService(db).get_or_build_profile(resume)
            JobMatchingService(db).evaluate_and_save(resume, profile, job)
    loaded = service._load_job_with_evals(job_id)
    return serialize_discovered_job(
        loaded, resume_id=resume_id, tracker_map=service._get_tracker_status_map()
    )


@router.post("/jobs/{job_id}/evaluate", response_model=JobEvaluationResponse)
def evaluate_job_against_resume(
    job_id: int,
    resume_id: int = Query(...),
    db: Session = Depends(get_db),
):
    resume = db.get(Resume, resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    job = db.get(DiscoveredJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    profile = ResumeProfileService(db).get_or_build_profile(resume)
    ev = JobMatchingService(db).evaluate_and_save(resume, profile, job)
    return serialize_evaluation(ev)


@router.patch("/jobs/{job_id}/save", response_model=DiscoveredJobResponse)
def toggle_save_discovered_job(
    job_id: int,
    payload: SaveJobToggleRequest,
    resume_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    service = JobDiscoveryService(db)
    job = service.toggle_save_job(job_id, payload.saved)
    return serialize_discovered_job(
        job, resume_id=resume_id, tracker_map=service._get_tracker_status_map()
    )


@router.post("/jobs/{job_id}/track", response_model=JobApplicationResponse)
def track_discovered_job(
    job_id: int,
    payload: TrackDiscoveredJobRequest,
    db: Session = Depends(get_db),
):
    job = db.get(DiscoveredJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    match_score: Optional[int] = None
    resume_label: Optional[str] = None

    if payload.resume_id:
        resume = db.get(Resume, payload.resume_id)
        if resume:
            resume_label = f"Original: {resume.filename}"
            profile = ResumeProfileService(db).get_or_build_profile(resume)
            ev = JobMatchingService(db).evaluate_and_save(resume, profile, job)
            match_score = int(round(ev.overall_match_pct))

    entry = ApplicationTrackingService(db).upsert_from_discovered_job(
        job=job,
        status=payload.status,
        resume_id=payload.resume_id,
        tailored_resume_id=payload.tailored_resume_id,
        resume_version_used=resume_label,
        match_score=match_score,
        notes=payload.notes,
    )
    return serialize_application(entry)


# ---- AI Resume Tailoring & PDF/DOCX Export ----

@router.post("/tailor", response_model=TailoredResumeResponse)
async def generate_tailored_resume(
    payload: GenerateTailoredResumeRequest,
    db: Session = Depends(get_db),
):
    tr = await ResumeTailoringService(db).generate_for_job(
        resume_id=payload.resume_id,
        job_id=payload.job_id,
    )
    return serialize_tailored_resume(tr)


@router.get("/tailored-resumes", response_model=List[TailoredResumeResponse])
def list_tailored_resumes(
    resume_id: Optional[int] = Query(default=None),
    job_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    items = ResumeTailoringService(db).list_tailored_resumes(resume_id=resume_id, job_id=job_id)
    return [serialize_tailored_resume(tr) for tr in items]


@router.get("/tailored-resumes/{tailored_id}/export/pdf")
def download_tailored_resume_pdf(
    tailored_id: int,
    db: Session = Depends(get_db),
):
    pdf_bytes, filename = ResumeTailoringService(db).export_pdf(tailored_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/tailored-resumes/{tailored_id}/export/docx")
def download_tailored_resume_docx(
    tailored_id: int,
    db: Session = Depends(get_db),
):
    docx_bytes, filename = ResumeTailoringService(db).export_docx(tailored_id)
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---- Job Application Automation (Mode A Assisted & Mode B Authorized Auto-Apply) ----

@router.post("/applications/prepare", response_model=ApplicationPackageResponse)
async def prepare_application_package(
    payload: PrepareApplicationRequest,
    db: Session = Depends(get_db),
):
    return await ApplicationPreparationService(db).prepare_package(payload)


@router.post(
    "/applications/packages/{package_id}/confirm-assisted",
    response_model=ApplicationPackageResponse,
)
def confirm_assisted_application(
    package_id: int,
    db: Session = Depends(get_db),
):
    return ApplicationPreparationService(db).confirm_assisted_submission(package_id)


@router.post(
    "/applications/packages/{package_id}/authorize-submit",
    response_model=ApplicationPackageResponse,
)
async def authorize_and_submit_application(
    package_id: int,
    payload: AuthorizeAutoSubmitRequest,
    db: Session = Depends(get_db),
):
    return await ApplicationPreparationService(db).execute_authorized_auto_submit(
        package_id=package_id,
        req=payload,
    )
