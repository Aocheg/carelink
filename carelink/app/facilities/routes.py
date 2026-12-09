from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.facilities.schemas import (
    FacilityCreate,
    FacilityResponse,
)
from app.facilities.service import (
    create_facility,
    get_facilities,
    get_facility_by_id,
)
from app.users.dependencies import require_permission
from app.users.models import User


router = APIRouter(
    prefix="/facilities",
    tags=["Facilities"]
)


@router.post(
    "/",
    response_model=FacilityResponse,
    status_code=201
)
def create_facility_endpoint(
    facility: FacilityCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("facilities:create")),
):
    return create_facility(db, facility)


@router.get(
    "/",
    response_model=list[FacilityResponse]
)
def get_facilities_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("facilities:read")),
):
    return get_facilities(db)


@router.get(
    "/{facility_id}",
    response_model=FacilityResponse
)
def get_facility_endpoint(
    facility_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("facilities:read")),
):
    facility = get_facility_by_id(db, facility_id)

    if facility is None:
        raise HTTPException(
            status_code=404,
            detail="Facility not found"
        )

    return facility