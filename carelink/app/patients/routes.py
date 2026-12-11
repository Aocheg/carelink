from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.patients.schemas import (
    PatientCreate,
    PatientResponse,
    PatientUpdate,
    NextOfKinCreate,
    NextOfKinResponse,
)
from app.patients.service import (
    create_patient,
    get_patients,
    get_patient_by_id,
    search_patients,
    find_duplicate_patient,
    update_patient,
    create_next_of_kin,
    get_next_of_kins,
)
from app.audit.service import create_audit_log
from app.users.dependencies import require_permission
from app.users.models import User

router = APIRouter(
    prefix="/patients",
    tags=["Patients"]
)


@router.post("/", response_model=PatientResponse, status_code=201)
def create_patient_endpoint(
    patient: PatientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:create")),
):
    existing_patient = find_duplicate_patient(
        db,
        patient.full_name,
        patient.date_of_birth,
    )

    if existing_patient:
        raise HTTPException(
            status_code=409,
            detail="A patient with the same name and date of birth already exists"
        )

    try:
        saved_patient = create_patient(db, patient)

        create_audit_log(
            db,
            user_id=current_user.id,
            action="CREATE",
            entity_type="PATIENT",
            entity_id=saved_patient.id,
            details=f"Patient {saved_patient.patient_number} registered"
        )

        db.commit()
        db.refresh(saved_patient)

        return saved_patient

    except Exception:
        db.rollback()
        raise

@router.get("/", response_model=list[PatientResponse])
def get_patients_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:read")),
):
    patients = get_patients(db)

    return patients


@router.get("/search", response_model=list[PatientResponse])
def search_patients_endpoint(
    name: str | None = None,
    phone_number: str | None = None,
    patient_number: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:read")),
):
    patients = search_patients(
        db,
        name=name,
        phone_number=phone_number,
        patient_number=patient_number,
    )

    return patients

@router.post(
    "/{patient_id}/next-of-kin",
    response_model=NextOfKinResponse
)
def create_next_of_kin_endpoint(
    patient_id: int,
    kin: NextOfKinCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:create")),
):
    patient = get_patient_by_id(db, patient_id)

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    return create_next_of_kin(
        db,
        patient_id,
        kin
    )


@router.get(
    "/{patient_id}/next-of-kin",
    response_model=list[NextOfKinResponse]
)
def get_next_of_kins_endpoint(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:read")),
):
    patient = get_patient_by_id(db, patient_id)

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    return get_next_of_kins(
        db,
        patient_id
    )
    

@router.get("/{patient_id}", response_model=PatientResponse)
def get_patient_endpoint(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:read")),
):
    patient = get_patient_by_id(db, patient_id)

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    return patient


@router.patch("/{patient_id}", response_model=PatientResponse)
def update_patient_endpoint(
    patient_id: int,
    patient_update: PatientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patients:update")),
):
    try:
        return update_patient(
            db,
            patient_id=patient_id,
            update_data=patient_update,
            updated_by=current_user.id,
        )
    except ValueError as err:
        status_code = 404 if "not found" in str(err).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(err))


