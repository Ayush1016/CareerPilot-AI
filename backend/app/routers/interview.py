from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import serialize_interview_question, serialize_interview_session
from app.schemas.models import (
    InterviewQuestionResponse,
    InterviewSessionResponse,
    SubmitAnswerRequest,
)
from app.services.ai_service import ai_service
from app.services.document_parser import parse_uploaded_document

router = APIRouter(prefix="/api/interviews", tags=["AI Interview Preparation"])


@router.post("/sessions", response_model=InterviewSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_interview_session(
    target_role: str = Form(...),
    job_description: str = Form(...),
    company_name: Optional[str] = Form(default=None),
    category_focus: str = Form(default="mixed"),
    question_count: int = Form(default=6),
    resume_id: Optional[int] = Form(default=None),
    resume_file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)

    role_clean = target_role.strip()
    jd_clean = job_description.strip()
    if len(role_clean) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please specify a target role.")
    if len(jd_clean) < 25:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a job description with at least 25 characters.",
        )

    if category_focus not in {"mixed", "technical", "hr"}:
        category_focus = "mixed"
    question_count = max(3, min(10, question_count))

    resume = None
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
            detail="Please upload a resume or select an existing uploaded resume.",
        )

    questions_data, model_used = await ai_service.generate_interview_questions(
        resume_text=resume.extracted_text,
        job_description=jd_clean,
        target_role=role_clean,
        category_focus=category_focus,
        question_count=question_count,
    )

    session = repo.create_interview_session(
        resume_id=resume.id,
        target_role=role_clean,
        company_name=(company_name or "").strip() or None,
        job_description=jd_clean,
        category_focus=category_focus,
        questions_data=questions_data,
        model_used=model_used,
    )
    return serialize_interview_session(session)


@router.get("/sessions", response_model=List[InterviewSessionResponse])
def list_interview_sessions(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    return [serialize_interview_session(s) for s in repo.list_interview_sessions()]


@router.get("/sessions/{session_id}", response_model=InterviewSessionResponse)
def get_interview_session(session_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    session = repo.get_interview_session(session_id)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return serialize_interview_session(session)


@router.post("/questions/{question_id}/answer", response_model=InterviewQuestionResponse)
async def submit_and_evaluate_answer(
    question_id: int,
    payload: SubmitAnswerRequest,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    question = repo.get_interview_question(question_id)
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview question not found.")

    target_role = question.session.target_role if question.session else "Target Role"
    evaluation, _model_used = await ai_service.evaluate_interview_answer(
        target_role=target_role,
        category=question.category,
        question_text=question.question_text,
        suggested_answer=question.suggested_answer,
        user_answer=payload.user_answer.strip(),
    )

    updated = repo.save_answer_evaluation(
        question_id=question.id,
        user_answer=payload.user_answer.strip(),
        evaluation=evaluation,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview question not found.")
    return serialize_interview_question(updated)
