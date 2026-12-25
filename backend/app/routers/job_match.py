from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import serialize_job_match
from app.schemas.models import JobMatchResponse
from app.services.ai_service import ai_service
from app.services.document_parser import parse_uploaded_document

router = APIRouter(prefix="/api/job-match", tags=["Job Matching"])


@router.post("/analyze", response_model=JobMatchResponse)
async def analyze_job_match(
    resume_id: Optional[int] = Form(default=None),
    resume_file: Optional[UploadFile] = File(default=None),
    role_title: Optional[str] = Form(default=None),
    company_name: Optional[str] = Form(default=None),
    job_description: Optional[str] = Form(default=None),
    jd_file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)

    if resume_file and resume_file.filename:
        filename, file_type, size_bytes, extracted_text, word_count = await parse_uploaded_document(
            resume_file, allow_txt=False
        )
        resume = repo.create_resume(
            filename=filename,
            file_type=file_type,
            file_size_bytes=size_bytes,
            extracted_text=extracted_text,
            word_count=word_count,
        )
    elif resume_id is not None:
        resume = repo.get_resume(resume_id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected resume not found.")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a resume (PDF/DOCX) or select an existing uploaded resume.",
        )

    resolved_jd = (job_description or "").strip()
    if jd_file and jd_file.filename:
        _fn, _ft, _sz, jd_extracted, _wc = await parse_uploaded_document(
            jd_file, allow_txt=True, min_chars=30
        )
        resolved_jd = jd_extracted

    if len(resolved_jd) < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please paste or upload a job description with at least 30 characters.",
        )

    match_data, model_used = await ai_service.match_job(
        resume_text=resume.extracted_text,
        job_description=resolved_jd,
        role_title=(role_title or "").strip() or None,
        company_name=(company_name or "").strip() or None,
    )

    saved = repo.create_job_match(
        resume_id=resume.id,
        role_title=(role_title or "").strip() or match_data.get("detected_role_title") or "Target Role",
        company_name=(company_name or "").strip() or None,
        job_description=resolved_jd,
        data=match_data,
        model_used=model_used,
    )
    loaded = repo.get_job_match(saved.id)
    return serialize_job_match(loaded or saved)


@router.get("/history", response_model=List[JobMatchResponse])
def list_job_matches(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    return [serialize_job_match(item) for item in repo.list_job_matches()]


@router.get("/{match_id}", response_model=JobMatchResponse)
def get_job_match(match_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    item = repo.get_job_match(match_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job match report not found.")
    return serialize_job_match(item)
