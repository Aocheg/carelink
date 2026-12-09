from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.admissions.schemas import (
    AdmissionCreate,
    AdmissionDischarge,
    AdmissionResponse,
)
from app.admissions.service import (
    create_admission,
    discharge_admission,
    get_admissions,
    get_admission_by_id,
)
from app.users.dependencies import require_permission
from app.users.models import User


router = APIRouter(
    prefix="/admissions",
    tags=["Admissions"]
)


@router.post(
    "/",
    response_model=AdmissionResponse,
    status_code=201
)
def create_admission_endpoint(
    admission: AdmissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admissions:create")),
):
    try:
        secured_admission = admission.model_copy(
            update={"admitted_by": current_user.id}
        )
        return create_admission(
            db,
            secured_admission,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.get(
    "/",
    response_model=list[AdmissionResponse]
)
def get_admissions_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admissions:read")),
):
    return get_admissions(db)


@router.get(
    "/{admission_id}",
    response_model=AdmissionResponse
)
def get_admission_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admissions:read")),
):
    admission = get_admission_by_id(
        db,
        admission_id
    )

    if admission is None:
        raise HTTPException(
            status_code=404,
            detail="Admission not found"
        )

    return admission


@router.post(
    "/{admission_id}/discharge",
    response_model=AdmissionResponse,
)
def discharge_admission_endpoint(
    admission_id: int,
    discharge_data: AdmissionDischarge,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("discharge:authorize")),
):
    try:
        return discharge_admission(
            db,
            admission_id,
            discharged_by=current_user.id,
            discharge_summary=discharge_data.discharge_summary,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )