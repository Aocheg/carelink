from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admissions.models import Admission
from app.patients.models import Patient
from app.wards.models import Ward, Bed
from app.users.models import User
from app.audit.service import create_audit_log


def generate_admission_number(db: Session) -> str:
    result = db.execute(
        select(Admission.id)
        .order_by(Admission.id.desc())
    )

    last_id = result.scalars().first()

    next_id = (last_id or 0) + 1

    year = datetime.now(timezone.utc).year

    return f"ADM-{year}-{next_id:06d}"


def create_admission(
    db: Session,
    admission_data,
):
    patient = db.get(
        Patient,
        admission_data.patient_id
    )

    if patient is None:
        raise ValueError("Patient not found")

    bed = db.get(
        Bed,
        admission_data.bed_id
    )

    if bed is None:
        raise ValueError("Bed not found")

    ward_id = admission_data.ward_id or bed.ward_id
    ward = db.get(
        Ward,
        ward_id
    )

    if ward is None:
        raise ValueError("Ward not found")

    admitted_by = admission_data.admitted_by
    if admitted_by is None:
        fallback = db.execute(
            select(User).where(User.role.in_(("DOCTOR", "NURSE", "ADMIN")), User.is_active == True)
        ).scalars().first()
        admitted_by = fallback.id if fallback else 1

    user = db.get(
        User,
        admitted_by
    )

    if user is None:
        raise ValueError("Admitting healthcare worker not found")

    if not user.is_active:
        raise ValueError(
            "Admitting healthcare worker is inactive"
        )

    if user.role not in ("NURSE", "DOCTOR", "ADMIN"):
        raise ValueError(
            f"User with role '{user.role}' cannot admit patients. Only NURSE, DOCTOR, or ADMIN can admit patients."
        )

    if bed.ward_id != ward.id:
        raise ValueError(
            "Selected bed does not belong to selected ward"
        )

    if bed.status != "AVAILABLE":
        raise ValueError(
            "Selected bed is not available"
        )

    active_stmt = select(Admission).where(
        Admission.patient_id == admission_data.patient_id,
        Admission.status == "ACTIVE",
    )
    existing_active = db.execute(active_stmt).scalars().first()
    if existing_active:
        raise ValueError(
            f"Patient already has an active admission ({existing_active.admission_number}). "
            "A patient cannot have multiple concurrent active admissions."
        )

    admission_number = generate_admission_number(db)
    source = admission_data.source or "A&E/Emergency"
    reason = admission_data.reason_for_admission or admission_data.presenting_complaint or "Inpatient admission"
    complaint = admission_data.presenting_complaint or reason

    admission = Admission(
        admission_number=admission_number,
        patient_id=admission_data.patient_id,
        ward_id=ward.id,
        bed_id=admission_data.bed_id,
        source=source,
        reason_for_admission=reason,
        presenting_complaint=complaint,
        patient_account=(
            admission_data.patient_account
        ),
        doctor_assessment=(
            admission_data.doctor_assessment
        ),
        nursing_assessment=(
            admission_data.nursing_assessment
        ),
        nursing_diagnosis=(
            admission_data.nursing_diagnosis
        ),
        admitted_by=user.id,
        status="ACTIVE",
    )

    try:
        bed.status = "OCCUPIED"
        db.add(admission)

        db.flush()

        create_audit_log(
            db,
            user_id=admission.admitted_by,
            action="CREATE",
            entity_type="ADMISSION",
            entity_id=admission.id,
            details=f"Admission {admission.admission_number} created"
        )

        db.commit()
        db.refresh(admission)

        return admission

    except Exception:
        db.rollback()
        raise

def get_admissions(db: Session):
    result = db.execute(
        select(Admission)
        .order_by(Admission.id)
    )

    return result.scalars().all()


def get_admission_by_id(
    db: Session,
    admission_id: int
):
    result = db.execute(
        select(Admission).where(
            Admission.id == admission_id
        )
    )

    return result.scalar_one_or_none()


def discharge_admission(
    db: Session,
    admission_id: int,
    discharge_data: Any = None,
    discharged_by: int | None = None,
    discharge_summary: str | None = None,
):
    if discharge_data is not None:
        if hasattr(discharge_data, "discharged_by"):
            discharged_by = discharge_data.discharged_by
            discharge_summary = discharge_data.discharge_summary
        elif isinstance(discharge_data, int):
            discharged_by = discharge_data

    admission = db.get(Admission, admission_id)
    if admission is None:
        raise ValueError("Admission not found")

    if admission.status != "ACTIVE":
        raise ValueError(
            f"Admission is already discharged or inactive (status: {admission.status}) and cannot be discharged"
        )

    discharging_user = db.get(User, discharged_by)
    if discharging_user is None:
        raise ValueError("Discharging healthcare worker not found")

    if not discharging_user.is_active:
        raise ValueError("Discharging healthcare worker is inactive")

    if discharging_user.role not in ("DOCTOR", "ADMIN"):
        raise ValueError(
            f"User with role '{discharging_user.role}' cannot discharge patients. Only DOCTOR or ADMIN can discharge."
        )

    clean_summary = discharge_summary.strip() if discharge_summary else ""
    if not clean_summary:
        raise ValueError("Discharge summary cannot be empty")

    try:
        admission.status = "DISCHARGED"
        admission.discharged_at = datetime.now(timezone.utc)
        admission.discharge_summary = clean_summary
        admission.discharged_by = discharged_by

        # Free the allocated bed so it becomes available for new admissions
        bed = db.get(Bed, admission.bed_id)
        if bed:
            bed.status = "AVAILABLE"

        create_audit_log(
            db,
            user_id=discharged_by,
            action="DISCHARGE",
            entity_type="ADMISSION",
            entity_id=admission.id,
            details=f"Admission {admission.admission_number} discharged with summary",
        )
        db.commit()
        db.refresh(admission)
        return admission
    except Exception:
        db.rollback()
        raise


def get_admissions_by_patient(
    db: Session,
    patient_id: int,
):
    result = db.execute(
        select(Admission)
        .where(Admission.patient_id == patient_id)
        .order_by(Admission.admitted_at.desc())
    )
    return result.scalars().all()


def update_admission(
    db: Session,
    admission_id: int,
    update_data: Any,
    updated_by: int | None = None,
):
    admission = db.get(Admission, admission_id)
    if admission is None:
        raise ValueError("Admission not found")

    if admission.status != "ACTIVE":
        raise ValueError("Cannot update an inactive or discharged admission")

    changes = update_data.model_dump(exclude_unset=True)
    if not changes:
        raise ValueError("No fields provided for admission update")

    if "reason_for_admission" in changes:
        cleaned = (changes["reason_for_admission"] or "").strip()
        if not cleaned:
            raise ValueError("reason_for_admission cannot be empty")
        changes["reason_for_admission"] = cleaned

    for field, value in changes.items():
        setattr(admission, field, value)
    admission.updated_at = datetime.now(timezone.utc)

    try:
        db.flush()
        create_audit_log(
            db,
            user_id=updated_by,
            action="UPDATE",
            entity_type="ADMISSION",
            entity_id=admission.id,
            details=f"Admission {admission.admission_number} updated ({', '.join(sorted(changes.keys()))})",
        )
        db.commit()
        db.refresh(admission)
        return admission
    except Exception:
        db.rollback()
        raise


def transfer_admission(
    db: Session,
    admission_id: int,
    transfer_data: Any,
    transferred_by: int,
):
    admission = db.get(Admission, admission_id)
    if admission is None:
        raise ValueError("Admission not found")

    if admission.status != "ACTIVE":
        raise ValueError("Cannot transfer an inactive or discharged admission")

    user = db.get(User, transferred_by)
    if user is None or not user.is_active:
        raise ValueError("Transferring healthcare worker is invalid or inactive")
    if user.role not in ("NURSE", "DOCTOR", "ADMIN"):
        raise ValueError(
            f"User with role '{user.role}' cannot transfer patients. Only NURSE, DOCTOR, or ADMIN can transfer."
        )

    target_bed = db.get(Bed, transfer_data.target_bed_id)
    if target_bed is None:
        raise ValueError("Target bed not found")

    if target_bed.id == admission.bed_id:
        raise ValueError("Patient is already assigned to the selected bed")

    if target_bed.status != "AVAILABLE":
        raise ValueError("Target bed is not available")

    target_ward_id = transfer_data.target_ward_id or target_bed.ward_id
    target_ward = db.get(Ward, target_ward_id)
    if target_ward is None:
        raise ValueError("Target ward not found")

    if target_bed.ward_id != target_ward.id:
        raise ValueError("Target bed does not belong to target ward")

    old_bed = db.get(Bed, admission.bed_id)
    old_ward_id = admission.ward_id
    old_bed_id = admission.bed_id

    try:
        if old_bed:
            old_bed.status = "AVAILABLE"
        target_bed.status = "OCCUPIED"
        admission.ward_id = target_ward.id
        admission.bed_id = target_bed.id
        admission.updated_at = datetime.now(timezone.utc)
        db.flush()

        reason_note = f" Reason: {transfer_data.reason.strip()}" if getattr(transfer_data, "reason", None) else ""
        create_audit_log(
            db,
            user_id=transferred_by,
            action="TRANSFER",
            entity_type="ADMISSION",
            entity_id=admission.id,
            details=(
                f"Admission {admission.admission_number} transferred from "
                f"Ward {old_ward_id}/Bed {old_bed_id} to Ward {target_ward.id}/Bed {target_bed.id}.{reason_note}"
            ),
        )
        db.commit()
        db.refresh(admission)
        return admission
    except Exception:
        db.rollback()
        raise