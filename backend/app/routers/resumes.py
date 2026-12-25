from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import (
    serialize_resume_analysis,
    serialize_resume_detail,
    serialize_resume_summary,
)
from app.schemas.models import (
    ResumeAnalysisResponse,
    ResumeDetailResponse,
    ResumeRenameRequest,
    ResumeSummaryResponse,
)
from app.services.ai_service import ai_service
from app.services.document_parser import parse_uploaded_document_with_bytes
from app.services.job_hunter.resume_profile_service import ResumeProfileService

router = APIRouter(prefix="/api/resumes", tags=["Resumes"])


@router.post("/upload", response_model=ResumeDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename, file_type, size_bytes, extracted_text, word_count, raw_bytes = (
        await parse_uploaded_document_with_bytes(file, allow_txt=False)
    )
    repo = CareerPilotRepository(db)
    resume = repo.create_resume(
        filename=filename,
        file_type=file_type,
        file_size_bytes=size_bytes,
        extracted_text=extracted_text,
        word_count=word_count,
        raw_file_bytes=raw_bytes,
    )
    ResumeProfileService(db).get_or_build_profile(resume, force_rebuild=True)
    return serialize_resume_detail(resume)


@router.post("/analyze", response_model=ResumeAnalysisResponse)
async def upload_and_analyze_resume(
    file: Optional[UploadFile] = File(default=None),
    resume_id: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)

    if file and file.filename:
        filename, file_type, size_bytes, extracted_text, word_count, raw_bytes = (
            await parse_uploaded_document_with_bytes(file, allow_txt=False)
        )
        resume = repo.create_resume(
            filename=filename,
            file_type=file_type,
            file_size_bytes=size_bytes,
            extracted_text=extracted_text,
            word_count=word_count,
            raw_file_bytes=raw_bytes,
        )
        ResumeProfileService(db).get_or_build_profile(resume, force_rebuild=True)
    elif resume_id is not None:
        resume = repo.get_resume(resume_id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either a PDF/DOCX resume file or an existing resume_id.",
        )

    analysis_data, model_used = await ai_service.analyze_resume(resume.extracted_text)
    saved = repo.create_resume_analysis(
        resume_id=resume.id,
        data=analysis_data,
        model_used=model_used,
    )
    ResumeProfileService(db).get_or_build_profile(resume, force_rebuild=True)
    loaded = repo.get_resume_analysis(saved.id)
    return serialize_resume_analysis(loaded or saved)


@router.post("/{resume_id}/analyze", response_model=ResumeAnalysisResponse)
async def analyze_existing_resume(
    resume_id: int,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    resume = repo.get_resume(resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    analysis_data, model_used = await ai_service.analyze_resume(resume.extracted_text)
    saved = repo.create_resume_analysis(
        resume_id=resume.id,
        data=analysis_data,
        model_used=model_used,
    )
    ResumeProfileService(db).get_or_build_profile(resume, force_rebuild=True)
    loaded = repo.get_resume_analysis(saved.id)
    return serialize_resume_analysis(loaded or saved)


@router.patch("/{resume_id}", response_model=ResumeSummaryResponse)
def rename_resume(
    resume_id: int,
    payload: ResumeRenameRequest,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    updated = repo.rename_resume(resume_id, payload.display_name)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return serialize_resume_summary(updated)


@router.post("/{resume_id}/activate", response_model=ResumeSummaryResponse)
def activate_resume(
    resume_id: int,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    updated = repo.set_active_resume(resume_id)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return serialize_resume_summary(updated)


@router.get("/{resume_id}/file")
def preview_resume_file(
    resume_id: int,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    resume = repo.get_resume(resume_id)
    if not resume or not resume.raw_file_bytes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original binary file not stored for this resume; view extracted text preview instead.",
        )
    media_type = (
        "application/pdf"
        if resume.file_type == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    safe_name = (resume.display_name or resume.filename).replace('"', "")
    return Response(
        content=resume.raw_file_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@router.get("", response_model=List[ResumeSummaryResponse])
def list_resumes(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    return [serialize_resume_summary(r) for r in repo.list_resumes()]


@router.get("/analyses", response_model=List[ResumeAnalysisResponse])
def list_analyses(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    return [serialize_resume_analysis(a) for a in repo.list_resume_analyses()]


@router.get("/analyses/{analysis_id}", response_model=ResumeAnalysisResponse)
def get_analysis(analysis_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    analysis = repo.get_resume_analysis(analysis_id)
    if not analysis:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume analysis not found.")
    return serialize_resume_analysis(analysis)


@router.get("/{resume_id}", response_model=ResumeDetailResponse)
def get_resume(resume_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    resume = repo.get_resume(resume_id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return serialize_resume_detail(resume)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    deleted = repo.delete_resume(resume_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return None
