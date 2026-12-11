from datetime import date, datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import create_audit_log
from app.patients.models import Patient, NextOfKin


def generate_patient_number(db: Session) -> str:
    result = db.execute(
        select(func.max(Patient.id))
    )

    max_id = result.scalar_one()

    next_number = (max_id or 0) + 1

    return f"CL-{next_number:06d}"


def create_patient(db: Session, patient_data):
    patient_number = generate_patient_number(db)

    patient = Patient(
        patient_number=patient_number,
        full_name=patient_data.full_name,
        date_of_birth=patient_data.date_of_birth,
        sex=patient_data.sex,
        marital_status=patient_data.marital_status,
        religion=patient_data.religion,
        occupation=patient_data.occupation,
        address=patient_data.address,
        phone_number=patient_data.phone_number,
        blood_group=patient_data.blood_group,
        genotype=patient_data.genotype,
        allergy_status=patient_data.allergy_status,
        allergy_details=patient_data.allergy_details,
    )

    db.add(patient)

    try:
        db.flush()
    except IntegrityError:
        db.rollback()

        patient.patient_number = generate_patient_number(db)

        db.add(patient)
        db.flush()

    db.refresh(patient)

    return patient


def get_patients(db: Session):
    result = db.execute(
        select(Patient).order_by(Patient.id)
    )

    return result.scalars().all()

def get_patient_by_id(db: Session, patient_id: int):
    result = db.execute(
        select(Patient).where(Patient.id == patient_id)
    )

    return result.scalar_one_or_none()


def search_patients(
    db: Session,
    name: str | None = None,
    phone_number: str | None = None,
    patient_number: str | None = None,
):
    query = select(Patient)

    if name:
        query = query.where(
            Patient.full_name.ilike(f"%{name}%")
        )

    if phone_number:
        query = query.where(
            Patient.phone_number == phone_number
        )

    if patient_number:
        query = query.where(
            Patient.patient_number == patient_number
        )

    result = db.execute(query)

    return result.scalars().all()

def find_duplicate_patient(
    db: Session,
    full_name: str,
    date_of_birth: date | None,
):
    query = select(Patient).where(
        Patient.full_name.ilike(full_name)
    )

    if date_of_birth is not None:
        query = query.where(
            Patient.date_of_birth == date_of_birth
        )

    result = db.execute(query)

    return result.scalar_one_or_none()

def create_next_of_kin(db: Session, patient_id: int, kin_data):
    next_of_kin = NextOfKin(
        patient_id=patient_id,
        full_name=kin_data.full_name,
        relationship=kin_data.relationship,
        phone_number=kin_data.phone_number,
        address=kin_data.address,
        is_primary=kin_data.is_primary,
    )

    db.add(next_of_kin)
    db.commit()
    db.refresh(next_of_kin)

    return next_of_kin

def get_next_of_kins(db: Session, patient_id: int):
    result = db.execute(
        select(NextOfKin).where(
            NextOfKin.patient_id == patient_id
        )
    )

    return result.scalars().all()


def update_patient(
    db: Session,
    patient_id: int,
    update_data,
    updated_by: int | None = None,
):
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise ValueError("Patient not found")

    changes = update_data.model_dump(exclude_unset=True)
    if not changes:
        raise ValueError("No fields provided for patient update")

    if "full_name" in changes:
        cleaned_name = (changes["full_name"] or "").strip()
        if not cleaned_name:
            raise ValueError("Patient full_name cannot be empty")
        changes["full_name"] = cleaned_name

    if "allergy_status" in changes:
        cleaned_allergy = (changes["allergy_status"] or "").strip()
        if not cleaned_allergy:
            raise ValueError("Patient allergy_status cannot be empty")
        changes["allergy_status"] = cleaned_allergy

    for field, value in changes.items():
        setattr(patient, field, value)
    patient.updated_at = datetime.now(timezone.utc)

    try:
        db.flush()
        create_audit_log(
            db,
            user_id=updated_by,
            action="UPDATE",
            entity_type="PATIENT",
            entity_id=patient.id,
            details=f"Patient {patient.patient_number} updated ({', '.join(sorted(changes.keys()))})",
        )
        db.commit()
        db.refresh(patient)
        return patient
    except Exception:
        db.rollback()
        raise