from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.schemas import (
    AIStatusResponse,
    ChartQARequest,
    ChartQAResponse,
    DischargeDraftResponse,
    HandoverDraftResponse,
)
from app.ai.service import (
    answer_chart_question,
    draft_discharge_summary,
    draft_sbar_handover,
    get_ai_service_status,
)
from app.database.connection import get_db
from app.users.dependencies import get_current_user, require_permission, require_roles
from app.users.models import User

router = APIRouter(
    prefix="/ai",
    tags=["AI Clinical Assistant"],
)


@router.get(
    "/status",
    response_model=AIStatusResponse,
)
def ai_status_endpoint(
    current_user: User = Depends(get_current_user),
):
    return get_ai_service_status()


@router.post(
    "/handover-draft/{admission_id}",
    response_model=HandoverDraftResponse,
)
def ai_handover_draft_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "PHARMACIST", "ADMIN")),
):
    try:
        return draft_sbar_handover(
            db=db,
            admission_id=admission_id,
            actor_user_id=current_user.id,
        )
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.post(
    "/discharge-draft/{admission_id}",
    response_model=DischargeDraftResponse,
)
def ai_discharge_draft_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "ADMIN")),
):
    try:
        return draft_discharge_summary(
            db=db,
            admission_id=admission_id,
            actor_user_id=current_user.id,
        )
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.post(
    "/chart-qa/{admission_id}",
    response_model=ChartQAResponse,
)
def ai_chart_qa_endpoint(
    admission_id: int,
    payload: ChartQARequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical_notes:read")),
):
    try:
        return answer_chart_question(
            db=db,
            admission_id=admission_id,
            question=payload.question,
            actor_user_id=current_user.id,
        )
    except ValueError as err:
        status_code = 404 if "not found" in str(err).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(err))
