import base64
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import httpx
from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload
from app.config import get_settings
from app.db.models import (
    ApplicationPreparationPackage,
    DiscoveredJob,
    DiscoveredJobEvaluation,
    Resume,
    TailoredResume,
)
from app.schemas.job_hunter import (
    ApplicationPackageResponse,
    AuthorizeAutoSubmitRequest,
    PrepareApplicationRequest,
)
from app.services.ai_service import ai_service
from app.services.job_hunter.application_tracking_service import ApplicationTrackingService
from app.services.job_hunter.resume_profile_service import ResumeProfileService
from app.services.job_hunter.resume_tailoring_service import ResumeTailoringService


def _loads_list(raw: Optional[str]) -> List[Any]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except Exception:
        return []


def _loads_dict(raw: Optional[str]) -> Dict[str, str]:
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return {str(k): str(v) for k, v in val.items()} if isinstance(val, dict) else {}
    except Exception:
        return {}


def serialize_application_package(
    pkg: ApplicationPreparationPackage,
    resume_label: str,
) -> ApplicationPackageResponse:
    job = pkg.job
    return ApplicationPackageResponse(
        id=pkg.id,
        job_id=pkg.job_id,
        job_title=job.title if job else "Target Role",
        company_name=job.company_name if job else "Company",
        job_url=job.job_url if job else "",
        platform=job.platform if job else "Manual",
        resume_id=pkg.resume_id,
        tailored_resume_id=pkg.tailored_resume_id,
        resume_version_label=resume_label,
        mode=pkg.mode,
        cover_letter=pkg.cover_letter,
        screening_answers=_loads_list(pkg.screening_answers_json),
        autofill_fields=_loads_dict(pkg.autofill_fields_json),
        authorized_api_eligible=bool(pkg.authorized_api_eligible),
        eligibility_reason=pkg.eligibility_reason,
        user_authorized=bool(pkg.user_authorized),
        authorized_at=pkg.authorized_at,
        submission_status=pkg.submission_status,
        confirmation_id=pkg.confirmation_id,
        created_at=pkg.created_at,
    )


class ApplicationPreparationService:
    """
    Implements dual-mode Job Application Automation with strict ethical & platform compliance:
    - Mode A: Manual / Assisted Application (prepares tailored attachment, cover letter, screening answers,
      copyable form-fill fields, opens original portal URL, and logs confirmed user submission).
    - Mode B: Authorized Automatic Application (checks authorized ATS partner endpoint availability,
      requires explicit user authorization before dispatch, attaches customized resume, verifies real
      confirmation receipt ID, and updates Smart Application Tracker—never storing passwords or bypassing anti-bot controls).
    """

    def __init__(self, db: Session):
        self.db = db
        self.profile_service = ResumeProfileService(db)
        self.tailoring_service = ResumeTailoringService(db)
        self.tracking_service = ApplicationTrackingService(db)

    def check_auto_apply_eligibility(self, job: DiscoveredJob) -> tuple[bool, str]:
        settings = get_settings()
        if settings.authorized_apply_api_url:
            return (
                True,
                f"Authorized Partner Apply API endpoint is configured ({settings.authorized_apply_api_url}). "
                "Explicit user authorization is required prior to submission.",
            )
        return (
            False,
            f"{job.platform} does not expose an unauthenticated direct-apply API, and AUTHORIZED_APPLY_API_URL "
            "is not configured. Per platform compliance rules, CareerPilot never stores LinkedIn/Naukri passwords "
            "or bypasses CAPTCHAs/logins. Use Mode A (Assisted Application) to review your prepared answers, "
            "download your tailored PDF/DOCX resume, and submit directly on the original employer page.",
        )

    async def prepare_package(self, req: PrepareApplicationRequest) -> ApplicationPackageResponse:
        job = self.db.get(DiscoveredJob, req.job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        resume = self.db.get(Resume, req.resume_id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

        profile = self.profile_service.get_or_build_profile(resume)

        tailored: Optional[TailoredResume] = None
        if req.tailored_resume_id:
            tailored = self.db.get(TailoredResume, req.tailored_resume_id)
        else:
            # Automatically pick latest tailored version for this job+resume if one exists
            stmt = (
                select(TailoredResume)
                .where(
                    TailoredResume.original_resume_id == resume.id,
                    TailoredResume.job_id == job.id,
                )
                .order_by(desc(TailoredResume.created_at))
            )
            tailored = self.db.scalars(stmt).first()

        skills = _loads_list(profile.technical_skills_json)
        autofill_fields = {
            "Full Name": profile.candidate_name or "",
            "Email": profile.email or "",
            "Phone": profile.phone or "",
            "Location": profile.location or "",
            "Years of Experience": str(profile.years_of_experience),
            "Current Level": profile.seniority_level,
            "Highest Education": profile.education_level,
            "Core Skills": ", ".join(str(s) for s in skills[:16]),
            "Target Role": job.title,
            "Target Company": job.company_name,
            "Original Application URL": job.job_url,
        }

        cover_letter = tailored.cover_letter if tailored and tailored.cover_letter else ""
        screening_answers: List[Dict[str, str]] = []

        if req.use_ai_answers:
            ai_out, _model = await ai_service.generate_application_answers(
                resume_text=resume.extracted_text,
                job_title=job.title,
                company_name=job.company_name,
                job_description=job.description,
            )
            if not cover_letter:
                cover_letter = ai_out.get("cover_letter", "")
            screening_answers = ai_out.get("screening_answers", [])

        eligible, reason = self.check_auto_apply_eligibility(job)
        initial_status = "Awaiting Authorization" if (req.mode == "authorized_auto" and eligible) else "Prepared"

        pkg = ApplicationPreparationPackage(
            job_id=job.id,
            resume_id=resume.id,
            tailored_resume_id=tailored.id if tailored else None,
            mode=req.mode,
            cover_letter=cover_letter,
            screening_answers_json=json.dumps(screening_answers),
            autofill_fields_json=json.dumps(autofill_fields),
            authorized_api_eligible=1 if eligible else 0,
            eligibility_reason=reason,
            user_authorized=0,
            submission_status=initial_status,
        )
        self.db.add(pkg)
        self.db.commit()
        self.db.refresh(pkg)

        resume_label = tailored.version_label if tailored else f"Original: {resume.filename}"

        # Sync Smart Tracker to 'Ready to Apply' if not already Applied/beyond
        match_score = self._lookup_match_score(resume.id, job.id)
        self.tracking_service.upsert_from_discovered_job(
            job=job,
            status="Ready to Apply",
            resume_id=resume.id,
            tailored_resume_id=tailored.id if tailored else None,
            resume_version_used=resume_label,
            match_score=match_score,
            preserve_advanced_status=True,
        )

        loaded = self._get_package(pkg.id)
        return serialize_application_package(loaded, resume_label)

    def confirm_assisted_submission(self, package_id: int) -> ApplicationPackageResponse:
        """
        Mode A completion: User reviewed the prepared materials, submitted on the employer portal,
        and logs their submission into the Smart Application Tracker.
        """
        pkg = self._get_package(package_id)
        pkg.submission_status = "Submitted (User Confirmed via Assisted Mode)"
        self.db.commit()

        resume_label = self._resolve_resume_label(pkg)
        match_score = self._lookup_match_score(pkg.resume_id, pkg.job_id)

        if pkg.job:
            self.tracking_service.upsert_from_discovered_job(
                job=pkg.job,
                status="Applied",
                resume_id=pkg.resume_id,
                tailored_resume_id=pkg.tailored_resume_id,
                resume_version_used=resume_label,
                match_score=match_score,
                submission_mode="Manual / Assisted",
                applied_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                preserve_advanced_status=False,
            )

        return serialize_application_package(pkg, resume_label)

    async def execute_authorized_auto_submit(
        self, package_id: int, req: AuthorizeAutoSubmitRequest
    ) -> ApplicationPackageResponse:
        """
        Mode B execution: Requires explicit user authorization and an active authorized partner endpoint.
        Never simulates or fakes submission—only marks Submitted if a real confirmation ID is returned.
        """
        if not req.user_authorized:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit user authorization (user_authorized=true) is required before submitting.",
            )

        pkg = self._get_package(package_id)
        if not pkg.job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Associated job not found.")

        eligible, reason = self.check_auto_apply_eligibility(pkg.job)
        if not eligible:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=reason,
            )

        settings = get_settings()
        now_utc = datetime.now(timezone.utc)
        pkg.user_authorized = 1
        pkg.authorized_at = now_utc

        # Attach customized PDF resume if tailored exists, otherwise note original resume metadata
        attachment_b64 = None
        attachment_filename = None
        if pkg.tailored_resume_id:
            pdf_bytes, pdf_name = self.tailoring_service.export_pdf(pkg.tailored_resume_id)
            attachment_b64 = base64.b64encode(pdf_bytes).decode("ascii")
            attachment_filename = pdf_name

        autofill = _loads_dict(pkg.autofill_fields_json)
        outbound_payload = {
            "job_external_id": pkg.job.external_id,
            "job_url": pkg.job.job_url,
            "job_title": pkg.job.title,
            "company_name": pkg.job.company_name,
            "platform": pkg.job.platform,
            "applicant": {
                "name": req.applicant_name or autofill.get("Full Name", ""),
                "email": req.applicant_email or autofill.get("Email", ""),
                "phone": autofill.get("Phone", ""),
                "location": autofill.get("Location", ""),
            },
            "cover_letter": pkg.cover_letter,
            "screening_answers": _loads_list(pkg.screening_answers_json),
            "resume_attachment": {
                "filename": attachment_filename,
                "content_type": "application/pdf",
                "base64": attachment_b64,
            }
            if attachment_b64
            else None,
            "user_authorization": {
                "authorized": True,
                "authorized_at": now_utc.isoformat(),
            },
        }

        headers = {"Content-Type": "application/json"}
        if settings.authorized_apply_api_token:
            headers["Authorization"] = f"Bearer {settings.authorized_apply_api_token}"

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    settings.authorized_apply_api_url,
                    json=outbound_payload,
                    headers=headers,
                )
        except Exception as exc:
            pkg.submission_status = "Submission Failed"
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Authorized apply endpoint request failed: {exc}",
            ) from exc

        if resp.status_code not in {200, 201, 202}:
            pkg.submission_status = "Submission Failed"
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Authorized apply endpoint rejected submission with HTTP {resp.status_code}.",
            )

        try:
            receipt = resp.json()
        except Exception:
            receipt = {}

        confirmation_id = (
            receipt.get("confirmation_id")
            or receipt.get("application_id")
            or receipt.get("receipt_id")
            or receipt.get("id")
        )
        if not confirmation_id:
            pkg.submission_status = "Submission Failed (No Confirmation Receipt)"
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Endpoint returned HTTP 2xx without a confirmation_id; application was NOT marked as submitted.",
            )

        pkg.confirmation_id = str(confirmation_id)[:180]
        pkg.confirmation_receipt_json = json.dumps(receipt)
        pkg.submission_status = "Submitted"
        self.db.commit()
        self.db.refresh(pkg)

        resume_label = self._resolve_resume_label(pkg)
        match_score = self._lookup_match_score(pkg.resume_id, pkg.job_id)

        self.tracking_service.upsert_from_discovered_job(
            job=pkg.job,
            status="Applied",
            resume_id=pkg.resume_id,
            tailored_resume_id=pkg.tailored_resume_id,
            resume_version_used=resume_label,
            match_score=match_score,
            submission_mode="Authorized API",
            confirmation_id=pkg.confirmation_id,
            applied_date=now_utc.strftime("%Y-%m-%d"),
            preserve_advanced_status=False,
        )

        return serialize_application_package(pkg, resume_label)

    def _get_package(self, package_id: int) -> ApplicationPreparationPackage:
        stmt = (
            select(ApplicationPreparationPackage)
            .options(joinedload(ApplicationPreparationPackage.job))
            .where(ApplicationPreparationPackage.id == package_id)
        )
        pkg = self.db.scalars(stmt).first()
        if not pkg:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application package not found."
            )
        return pkg

    def _resolve_resume_label(self, pkg: ApplicationPreparationPackage) -> str:
        if pkg.tailored_resume_id:
            tr = self.db.get(TailoredResume, pkg.tailored_resume_id)
            if tr:
                return tr.version_label
        res = self.db.get(Resume, pkg.resume_id)
        return f"Original: {res.filename}" if res else f"Resume #{pkg.resume_id}"

    def _lookup_match_score(self, resume_id: int, job_id: int) -> Optional[int]:
        stmt = select(DiscoveredJobEvaluation).where(
            DiscoveredJobEvaluation.resume_id == resume_id,
            DiscoveredJobEvaluation.job_id == job_id,
        )
        ev = self.db.scalars(stmt).first()
        return int(round(ev.overall_match_pct)) if ev else None
