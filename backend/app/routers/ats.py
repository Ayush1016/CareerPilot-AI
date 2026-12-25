from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import serialize_ats_analysis
from app.schemas.models import ATSAnalysisResponse
from app.services.ai_service import ai_service
from app.services.document_parser import parse_uploaded_document

router = APIRouter(prefix="/api/ats", tags=["ATS Analyzer"])


@router.post("/analyze", response_model=ATSAnalysisResponse)
async def run_ats_analysis(
    resume_id: Optional[int] = Form(default=None),
    resume_file: Optional[UploadFile] = File(default=None),
    job_title: Optional[str] = Form(default=None),
    job_description: Optional[str] = Form(default=None),
    jd_file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)

    # Resolve Resume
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

    # Resolve Job Description (pasted text or uploaded PDF/DOCX/TXT)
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

    ats_data, model_used = await ai_service.analyze_ats(
        resume_text=resume.extracted_text,
        job_description=resolved_jd,
        job_title=(job_title or "").strip() or None,
    )

    saved = repo.create_ats_analysis(
        resume_id=resume.id,
        job_title=(job_title or "").strip() or ats_data.get("detected_job_title") or "Target Role",
        job_description=resolved_jd,
        data=ats_data,
        model_used=model_used,
    )
    loaded = repo.get_ats_analysis(saved.id)
    return serialize_ats_analysis(loaded or saved)


@router.get("/history", response_model=List[ATSAnalysisResponse])
def list_ats_history(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    return [serialize_ats_analysis(item) for item in repo.list_ats_analyses()]


@router.get("/{ats_id}", response_model=ATSAnalysisResponse)
def get_ats_result(ats_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    item = repo.get_ats_analysis(ats_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ATS analysis not found.")
    return serialize_ats_analysis(item)
