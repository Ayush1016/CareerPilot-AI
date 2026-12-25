from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.repository import CareerPilotRepository
from app.routers.serializers import serialize_application
from app.schemas.job_hunter import SmartTrackerAnalyticsResponse
from app.schemas.models import (
    JobApplicationCreateRequest,
    JobApplicationResponse,
    JobApplicationUpdateRequest,
)
from app.services.job_hunter.application_tracking_service import (
    ApplicationTrackingService,
    normalize_tracker_status,
)

router = APIRouter(prefix="/api/applications", tags=["Application Tracker"])


@router.get("/analytics", response_model=SmartTrackerAnalyticsResponse)
def get_application_analytics(db: Session = Depends(get_db)):
    return ApplicationTrackingService(db).get_analytics()


@router.get("", response_model=List[JobApplicationResponse])
def list_applications(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    return [serialize_application(a) for a in repo.list_applications(status=status_filter)]


@router.post("", response_model=JobApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: JobApplicationCreateRequest,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    data = payload.model_dump()
    data["status"] = normalize_tracker_status(data["status"])
    created = repo.create_application(data)
    return serialize_application(created)


@router.patch("/{app_id}", response_model=JobApplicationResponse)
def update_application(
    app_id: int,
    payload: JobApplicationUpdateRequest,
    db: Session = Depends(get_db),
):
    repo = CareerPilotRepository(db)
    update_dict = payload.model_dump(exclude_unset=True)
    if "status" in update_dict and update_dict["status"]:
        update_dict["status"] = normalize_tracker_status(update_dict["status"])
    updated = repo.update_application(app_id, update_dict)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job application not found.")
    return serialize_application(updated)


@router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(app_id: int, db: Session = Depends(get_db)):
    repo = CareerPilotRepository(db)
    deleted = repo.delete_application(app_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job application not found.")
    return None
