from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import serialize_improvement
from app.schemas.models import ImproveContentRequest, ResumeImprovementResponse
from app.services.ai_service import ai_service

router = APIRouter(prefix="/api/improver", tags=["AI Resume Improver"])


@router.post("/improve", response_model=ResumeImprovementResponse)
async def improve_content(
    payload: ImproveContentRequest,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    result_data, model_used = await ai_service.improve_resume_section(
        section_type=payload.section_type,
        content=payload.content.strip(),
        target_role=payload.target_role.strip() if payload.target_role else None,
        job_context=payload.job_context.strip() if payload.job_context else None,
    )
    saved = repo.create_improvement(
        section_type=payload.section_type,
        target_role=payload.target_role.strip() if payload.target_role else None,
        original_content=payload.content.strip(),
        data=result_data,
        model_used=model_used,
    )
    return serialize_improvement(saved)


@router.get("/history", response_model=List[ResumeImprovementResponse])
def list_improvement_history(db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    return [serialize_improvement(item) for item in repo.list_improvements()]
