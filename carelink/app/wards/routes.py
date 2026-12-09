from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.facilities.service import get_facility_by_id
from app.users.dependencies import require_permission
from app.users.models import User
from app.wards.schemas import (
    WardCreate,
    WardResponse,
    BedCreate,
    BedResponse,
)
from app.wards.service import (
    create_ward,
    get_wards,
    get_ward_by_id,
    create_bed,
    get_beds,
    get_beds_by_ward,
    get_bed_by_id,
)


router = APIRouter(
    prefix="/wards",
    tags=["Wards"]
)


@router.post(
    "/",
    response_model=WardResponse,
    status_code=201
)
def create_ward_endpoint(
    ward: WardCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:create")),
):
    facility = get_facility_by_id(
        db,
        ward.facility_id
    )

    if facility is None:
        raise HTTPException(
            status_code=404,
            detail="Facility not found"
        )

    return create_ward(db, ward)


@router.get(
    "/",
    response_model=list[WardResponse]
)
def get_wards_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:read")),
):
    return get_wards(db)


@router.get(
    "/{ward_id}",
    response_model=WardResponse
)
def get_ward_endpoint(
    ward_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:read")),
):
    ward = get_ward_by_id(db, ward_id)

    if ward is None:
        raise HTTPException(
            status_code=404,
            detail="Ward not found"
        )

    return ward


@router.post(
    "/beds",
    response_model=BedResponse,
    status_code=201
)
def create_bed_endpoint(
    bed: BedCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:create")),
):
    ward = get_ward_by_id(
        db,
        bed.ward_id
    )

    if ward is None:
        raise HTTPException(
            status_code=404,
            detail="Ward not found"
        )

    return create_bed(db, bed)


@router.get(
    "/beds/all",
    response_model=list[BedResponse]
)
def get_beds_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:read")),
):
    return get_beds(db)


@router.get(
    "/{ward_id}/beds",
    response_model=list[BedResponse]
)
def get_ward_beds_endpoint(
    ward_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:read")),
):
    ward = get_ward_by_id(db, ward_id)

    if ward is None:
        raise HTTPException(
            status_code=404,
            detail="Ward not found"
        )

    return get_beds_by_ward(db, ward_id)


@router.get(
    "/beds/{bed_id}",
    response_model=BedResponse,
)
def get_bed_endpoint(
    bed_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("wards:read")),
):
    bed = get_bed_by_id(db, bed_id)
    if bed is None:
        raise HTTPException(
            status_code=404,
            detail="Bed not found",
        )
    return bed