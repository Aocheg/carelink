from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.clinical.fhir import export_patient_fhir_bundle
from app.clinical.watchdog import watchdog
from app.clinical.schemas import (
    ClinicalNoteCreate,
    ClinicalNoteResponse,
    HandoverSummary,
    TimelineEvent,
    WatchdogAlertAction,
)
from app.clinical.service import (
    create_clinical_note,
    generate_handover_summary,
    get_admission_alerts,
    get_clinical_notes_by_admission,
    get_unified_clinical_timeline,
)
from app.database.connection import get_db
from app.users.dependencies import get_current_user, require_permission, require_roles
from app.users.models import User

router = APIRouter(
    prefix="/clinical",
    tags=["Clinical"],
)


@router.post(
    "/notes",
    response_model=ClinicalNoteResponse,
    status_code=201,
)
def create_clinical_note_endpoint(
    note: ClinicalNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical_notes:create")),
):
    try:
        secured_note = note.model_copy(
            update={"author_id": current_user.id}
        )
        return create_clinical_note(db, secured_note)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@router.get(
    "/notes/admission/{admission_id}",
    response_model=list[ClinicalNoteResponse],
)
def get_clinical_notes_endpoint(
    admission_id: int,
    note_type: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical_notes:read")),
):
    try:
        return get_clinical_notes_by_admission(db, admission_id, note_type=note_type)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.get(
    "/handover/{admission_id}",
    response_model=HandoverSummary,
)
def get_handover_summary_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical_notes:read")),
):
    try:
        return generate_handover_summary(db, admission_id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.get(
    "/timeline/{admission_id}",
    response_model=list[TimelineEvent],
)
def get_unified_clinical_timeline_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical_notes:read")),
):
    try:
        return get_unified_clinical_timeline(db, admission_id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.get(
    "/alerts/{admission_id}",
)
def get_admission_alerts_endpoint(
    admission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("vitals:read")),
):
    try:
        return get_admission_alerts(db, admission_id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.get(
    "/fhir/{patient_id}",
)
def get_patient_fhir_bundle_endpoint(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "ADMIN")),
):
    """
    HL7 FHIR Release 4 Export Gateway:
    Serializes patient demographics, inpatient encounters, vital signs, and NEWS2 observations
    into an international FHIR R4 JSON collection bundle using standard LOINC and UCUM codes.
    Gated by Zero-Trust RBAC (DOCTOR, NURSE, ADMIN) and audited for statutory NDPA 2023 compliance.
    """
    try:
        return export_patient_fhir_bundle(
            db=db,
            patient_id=patient_id,
            requesting_user_id=current_user.id,
        )
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.post(
    "/watchdog/scan",
)
def run_clinical_watchdog_scan_endpoint(
    force_ignore_cooldown: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "ADMIN")),
):
    """
    Triggers an in-process clinical safety watchdog scan across all active inpatient admissions.
    Evaluates critical NEWS2 score deterioration, overdue STAT/URGENT investigations, and
    shift handover gaps with anti-fatigue debounce caching and SHA-256 chained audit trails.
    """
    alerts = watchdog.scan_facility_safety(
        db=db,
        actor_id=current_user.id,
        force_ignore_cooldown=force_ignore_cooldown,
    )
    return {
        "status": "COMPLETED",
        "alerts_triggered_count": len(alerts),
        "alerts": alerts,
    }


@router.get(
    "/watchdog/alerts",
)
def get_clinical_watchdog_alerts_endpoint(
    status: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "ADMIN")),
):
    """Returns persisted active safety alerts tracked by the clinical watchdog."""
    return watchdog.get_active_alerts(db=db, status=status)


@router.post(
    "/watchdog/alerts/{alert_id}/acknowledge",
)
def acknowledge_watchdog_alert_endpoint(
    alert_id: int,
    payload: WatchdogAlertAction | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "ADMIN")),
):
    """Acknowledges a persisted clinical watchdog safety alert with SHA-256 audit logging."""
    try:
        return watchdog.acknowledge_alert(
            db=db,
            alert_id=alert_id,
            user_id=current_user.id,
            note=payload.note if payload else None,
        )
    except ValueError as err:
        status_code = 404 if "not found" in str(err).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(err))


@router.post(
    "/watchdog/alerts/{alert_id}/resolve",
)
def resolve_watchdog_alert_endpoint(
    alert_id: int,
    payload: WatchdogAlertAction | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "ADMIN")),
):
    """Resolves a persisted clinical watchdog safety alert with SHA-256 audit logging."""
    try:
        return watchdog.resolve_alert(
            db=db,
            alert_id=alert_id,
            user_id=current_user.id,
            note=payload.note if payload else None,
        )
    except ValueError as err:
        status_code = 404 if "not found" in str(err).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(err))


@router.get(
    "/watchdog/status",
)
def get_clinical_watchdog_status_endpoint(
    current_user: User = Depends(require_roles("DOCTOR", "NURSE", "ADMIN")),
):
    """Returns telemetry metrics and operational status for the clinical watchdog engine."""
    return watchdog.get_status()
