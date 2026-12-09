from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.medications.schemas import (
    MedicationAdministrationCreate,
    MedicationAdministrationResponse,
    MedicationOrderCreate,
    MedicationOrderDiscontinue,
    MedicationOrderResponse,
)
from app.medications.service import (
    create_medication_administration,
    create_medication_order,
    discontinue_medication_order,
    get_medication_administration_by_id,
    get_medication_administrations_by_order,
    get_medication_order_by_id,
    get_medication_orders_by_admission,
)
from app.users.dependencies import require_permission
from app.users.models import User


router = APIRouter(
    prefix="/medications",
    tags=["Medications"],
)


@router.post(
    "/",
    response_model=MedicationOrderResponse,
    status_code=201,
)
def create_medication_order_endpoint(
    medication: MedicationOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:prescribe")),
):
    try:
        secured_medication = medication.model_copy(
            update={"prescribed_by": current_user.id}
        )
        return create_medication_order(
            db,
            secured_medication,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.post(
    "/{medication_order_id}/discontinue",
    response_model=MedicationOrderResponse,
)
def discontinue_medication_order_endpoint(
    medication_order_id: int,
    discontinue_data: MedicationOrderDiscontinue,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:prescribe")),
):
    try:
        return discontinue_medication_order(
            db,
            medication_order_id,
            discontinued_by=current_user.id,
            reason=discontinue_data.reason,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.get(
    "/admission/{admission_id}",
    response_model=list[MedicationOrderResponse],
)
def get_medication_orders_by_admission_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:read")),
):
    try:
        return get_medication_orders_by_admission(
            db,
            admission_id,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )


@router.post(
    "/administrations",
    response_model=MedicationAdministrationResponse,
    status_code=201,
)
def create_medication_administration_endpoint(
    administration: MedicationAdministrationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:administer")),
):
    try:
        secured_admin = administration.model_copy(
            update={"administered_by": current_user.id}
        )
        return create_medication_administration(
            db,
            secured_admin,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.get(
    "/administrations/{administration_id}",
    response_model=MedicationAdministrationResponse,
)
def get_medication_administration_endpoint(
    administration_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:read")),
):
    administration = get_medication_administration_by_id(
        db,
        administration_id,
    )

    if administration is None:
        raise HTTPException(
            status_code=404,
            detail="Medication administration not found",
        )

    return administration


@router.get(
    "/order/{medication_order_id}/administrations",
    response_model=list[MedicationAdministrationResponse],
)
def get_medication_administrations_by_order_endpoint(
    medication_order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:read")),
):
    try:
        return get_medication_administrations_by_order(
            db,
            medication_order_id,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )


@router.get(
    "/{medication_order_id}",
    response_model=MedicationOrderResponse,
)
def get_medication_order_endpoint(
    medication_order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("medications:read")),
):
    medication_order = get_medication_order_by_id(
        db,
        medication_order_id,
    )

    if medication_order is None:
        raise HTTPException(
            status_code=404,
            detail="Medication order not found",
        )

    return medication_order