from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.investigations.schemas import (
    InvestigationCollectRequest,
    InvestigationOrderCreate,
    InvestigationOrderResponse,
    InvestigationResultCreate,
    InvestigationResultResponse,
)
from app.investigations.service import (
    collect_investigation_specimen,
    create_investigation_order,
    get_investigations_by_admission,
    get_late_investigations,
    record_investigation_result,
)
from app.users.dependencies import require_permission, require_roles
from app.users.models import User

router = APIRouter(
    prefix="/investigations",
    tags=["Investigations"],
)


@router.post(
    "/orders",
    response_model=InvestigationOrderResponse,
    status_code=201,
)
def create_investigation_order_endpoint(
    order: InvestigationOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("investigations:order")),
):
    try:
        secured_order = order.model_copy(
            update={"ordered_by": current_user.id}
        )
        return create_investigation_order(db, secured_order)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@router.post(
    "/orders/{order_id}/collect",
    response_model=InvestigationOrderResponse,
)
def collect_investigation_specimen_endpoint(
    order_id: int,
    payload: InvestigationCollectRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("NURSE", "LABORATORY_STAFF", "LAB_TECH", "DOCTOR", "ADMIN")),
):
    try:
        return collect_investigation_specimen(
            db,
            order_id=order_id,
            collected_by=current_user.id,
            notes=payload.notes if payload else None,
        )
    except ValueError as err:
        status_code = 404 if "not found" in str(err).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(err))


@router.get(
    "/admission/{admission_id}",
    response_model=list[InvestigationOrderResponse],
)
def get_investigations_by_admission_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("investigations:read")),
):
    try:
        return get_investigations_by_admission(db, admission_id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.post(
    "/results",
    response_model=InvestigationResultResponse,
    status_code=201,
)
def record_investigation_result_endpoint(
    result: InvestigationResultCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("investigations:record")),
):
    try:
        secured_result = result.model_copy(
            update={"recorded_by": current_user.id}
        )
        return record_investigation_result(db, secured_result)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@router.get(
    "/late",
)
def get_late_investigations_endpoint(
    routine_hours: int = 24,
    urgent_hours: int = 6,
    stat_hours: int = 2,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("investigations:read")),
):
    return get_late_investigations(
        db,
        routine_threshold_hours=routine_hours,
        urgent_threshold_hours=urgent_hours,
        stat_threshold_hours=stat_hours,
    )
