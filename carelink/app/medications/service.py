from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admissions.models import Admission
from app.audit.service import create_audit_log
from app.medications.models import (
    MedicationAdministration,
    MedicationOrder,
)
from app.patients.models import Patient
from app.users.models import User


_ALLERGY_CLASS_DRUGS: dict[str, tuple[str, ...]] = {
    "penicillin": (
        "penicillin",
        "amoxicillin",
        "ampicillin",
        "co-amoxiclav",
        "augmentin",
        "piperacillin",
        "flucloxacillin",
        "cloxacillin",
    ),
    "cephalosporin": ("ceftriaxone", "cefazolin", "cefuroxime", "cefixime", "cefotaxime"),
    "sulfa": ("sulfamethoxazole", "cotrimoxazole", "co-trimoxazole", "bactrim", "sulfadiazine"),
    "sulfonamide": ("sulfamethoxazole", "cotrimoxazole", "co-trimoxazole", "bactrim", "sulfadiazine"),
    "nsaid": ("ibuprofen", "diclofenac", "naproxen", "aspirin", "ketorolac", "piroxicam"),
    "aspirin": ("aspirin", "acetylsalicylic"),
    "macrolide": ("azithromycin", "erythromycin", "clarithromycin"),
    "fluoroquinolone": ("ciprofloxacin", "levofloxacin", "moxifloxacin", "ofloxacin"),
}


def evaluate_medication_safety(
    db: Session,
    admission_id: int,
    medication_name: str,
) -> dict[str, Any]:
    """
    Screens a proposed medication against patient allergies and existing active orders.
    """
    admission = db.get(Admission, admission_id)
    if admission is None:
        raise ValueError("Admission not found")

    patient = db.get(Patient, admission.patient_id)
    med_clean = medication_name.strip().lower()
    warnings: list[str] = []
    has_allergy_risk = False
    has_duplicate_order = False

    if patient is not None:
        status_raw = (patient.allergy_status or "").strip()
        details_raw = (patient.allergy_details or "").strip()
        allergy_blob = f"{status_raw} {details_raw}".lower()
        nkda_values = {"no", "none", "nkda", "no known allergy", "no_known_allergies", "nka"}

        if status_raw.lower() not in nkda_values and allergy_blob.strip():
            # Direct substance match
            med_tokens = [tok for tok in med_clean.replace("-", " ").split() if len(tok) >= 4]
            if any(tok in allergy_blob for tok in med_tokens):
                has_allergy_risk = True
                warnings.append(
                    f"Allergy alert: '{medication_name}' matches documented allergy ({status_raw}"
                    + (f" - {details_raw}" if details_raw else "")
                    + ")."
                )
            else:
                for allergy_class, drugs in _ALLERGY_CLASS_DRUGS.items():
                    if allergy_class in allergy_blob and any(drug in med_clean for drug in drugs):
                        has_allergy_risk = True
                        warnings.append(
                            f"Allergy cross-match: '{medication_name}' belongs to '{allergy_class}' class "
                            f"(patient allergy: {status_raw}"
                            + (f" - {details_raw}" if details_raw else "")
                            + ")."
                        )
                        break

    active_stmt = select(MedicationOrder).where(
        MedicationOrder.admission_id == admission_id,
        MedicationOrder.status == "ACTIVE",
    )
    active_orders = db.execute(active_stmt).scalars().all()
    for existing in active_orders:
        if existing.medication_name.strip().lower() == med_clean:
            has_duplicate_order = True
            warnings.append(
                f"Duplicate active order: '{existing.medication_name}' ({existing.dose} {existing.frequency}) "
                f"is already ACTIVE on this admission."
            )
            break

    return {
        "admission_id": admission_id,
        "medication_name": medication_name.strip(),
        "has_allergy_risk": has_allergy_risk,
        "has_duplicate_order": has_duplicate_order,
        "warnings": warnings,
    }


def create_medication_order(
    db: Session,
    medication_data,
):
    admission = db.get(
        Admission,
        medication_data.admission_id,
    )

    if admission is None:
        raise ValueError("Admission not found")

    user = db.get(
        User,
        medication_data.prescribed_by,
    )

    if user is None:
        raise ValueError(
            "Prescribing healthcare worker not found"
        )

    if not user.is_active:
        raise ValueError(
            "Prescribing healthcare worker is inactive"
        )

    if user.role not in ("DOCTOR", "ADMIN"):
        raise ValueError(
            f"User with role '{user.role}' cannot prescribe medications. Only DOCTOR or ADMIN can prescribe."
        )

    if medication_data.status != "ACTIVE":

        raise ValueError(
            "New medication orders must have status ACTIVE"
        )

    safety = evaluate_medication_safety(
        db,
        admission_id=medication_data.admission_id,
        medication_name=medication_data.medication_name,
    )
    warnings = safety["warnings"]
    enforce_checks = getattr(medication_data, "enforce_safety_checks", False)
    override_warnings = getattr(medication_data, "override_safety_warnings", False)
    override_reason = getattr(medication_data, "override_reason", None)

    if warnings and enforce_checks and not override_warnings:
        raise ValueError(" ; ".join(warnings))

    safety_warnings_text = " | ".join(warnings) if warnings else None
    if warnings and override_warnings and override_reason:
        safety_warnings_text = f"{safety_warnings_text} [OVERRIDDEN: {override_reason.strip()}]"

    medication_order = MedicationOrder(
        admission_id=medication_data.admission_id,
        medication_name=medication_data.medication_name,
        dose=medication_data.dose,
        route=medication_data.route,
        frequency=medication_data.frequency,
        start_date=medication_data.start_date,
        end_date=medication_data.end_date,
        prescribed_by=medication_data.prescribed_by,
        status="ACTIVE",
        instructions=medication_data.instructions,
        dispense_status="PENDING",
        safety_warnings=safety_warnings_text,
    )

    try:
        db.add(medication_order)
        db.flush()

        audit_detail = (
            f"Medication order "
            f"{medication_order.medication_name} "
            f"created for admission "
            f"{medication_order.admission_id}"
        )
        if safety_warnings_text:
            audit_detail += f" [SAFETY WARNING: {safety_warnings_text}]"

        create_audit_log(
            db,
            user_id=medication_order.prescribed_by,
            action="CREATE",
            entity_type="MEDICATION_ORDER",
            entity_id=medication_order.id,
            details=audit_detail,
        )

        db.commit()
        db.refresh(medication_order)
        return medication_order

    except Exception:
        db.rollback()
        raise


def get_medication_orders_by_admission(
    db: Session,
    admission_id: int,
):
    admission = db.get(
        Admission,
        admission_id,
    )

    if admission is None:
        raise ValueError("Admission not found")

    result = db.execute(
        select(MedicationOrder)
        .where(
            MedicationOrder.admission_id == admission_id
        )
        .order_by(MedicationOrder.id)
    )

    return result.scalars().all()


def get_medication_order_by_id(
    db: Session,
    medication_order_id: int,
):
    result = db.execute(
        select(MedicationOrder)
        .where(
            MedicationOrder.id == medication_order_id
        )
    )

    return result.scalar_one_or_none()


def create_medication_administration(
    db: Session,
    administration_data,
):
    medication_order = db.get(
        MedicationOrder,
        administration_data.medication_order_id,
    )

    if medication_order is None:
        raise ValueError("Medication order not found")

    if medication_order.status != "ACTIVE":
        raise ValueError(
            "Medication order is not active"
        )

    user = db.get(
        User,
        administration_data.administered_by,
    )

    if user is None:
        raise ValueError(
            "Administering healthcare worker not found"
        )

    if not user.is_active:
        raise ValueError(
            "Administering healthcare worker is inactive"
        )

    if user.role not in ("NURSE", "DOCTOR", "ADMIN"):
        raise ValueError(
            f"User with role '{user.role}' cannot administer medications. Only NURSE, DOCTOR, or ADMIN can administer."
        )

    administration = MedicationAdministration(

        medication_order_id=(
            administration_data.medication_order_id
        ),
        administered_by=(
            administration_data.administered_by
        ),
        administered_at=(
            administration_data.administered_at
        ),
        status=administration_data.status,
        not_administered_reason=(
            administration_data.not_administered_reason
        ),
        notes=administration_data.notes,
    )

    try:
        db.add(administration)
        db.flush()

        create_audit_log(
            db,
            user_id=administration.administered_by,
            action="CREATE",
            entity_type="MEDICATION_ADMINISTRATION",
            entity_id=administration.id,
            details=(
                f"Medication administration recorded "
                f"for medication order "
                f"{administration.medication_order_id} "
                f"with status "
                f"{administration.status}"
            ),
        )

        db.commit()
        db.refresh(administration)
        return administration

    except Exception:
        db.rollback()
        raise


def get_medication_administration_by_id(
    db: Session,
    administration_id: int,
):
    result = db.execute(
        select(MedicationAdministration)
        .where(
            MedicationAdministration.id == administration_id
        )
    )

    return result.scalar_one_or_none()


def get_medication_administrations_by_order(
    db: Session,
    medication_order_id: int,
):
    medication_order = db.get(
        MedicationOrder,
        medication_order_id,
    )

    if medication_order is None:
        raise ValueError("Medication order not found")

    result = db.execute(
        select(MedicationAdministration)
        .where(
            MedicationAdministration.medication_order_id
            == medication_order_id
        )
        .order_by(MedicationAdministration.id)
    )

    return result.scalars().all()


def discontinue_medication_order(
    db: Session,
    medication_order_id: int,
    discontinue_data: Any = None,
    discontinued_by: int | None = None,
    reason: str | None = None,
):
    if discontinue_data is not None:
        if hasattr(discontinue_data, "discontinued_by"):
            discontinued_by = discontinue_data.discontinued_by
            reason = discontinue_data.reason
        elif isinstance(discontinue_data, int):
            discontinued_by = discontinue_data

    medication_order = db.get(MedicationOrder, medication_order_id)
    if medication_order is None:
        raise ValueError("Medication order not found")

    if medication_order.status != "ACTIVE":
        raise ValueError(f"Cannot discontinue order with status {medication_order.status}")

    user = db.get(User, discontinued_by)
    if user is None:
        raise ValueError("Healthcare worker not found")

    if not user.is_active:
        raise ValueError("Healthcare worker is inactive")

    if user.role not in ("DOCTOR", "ADMIN"):
        raise ValueError(
            f"User with role '{user.role}' cannot discontinue medication orders. Only DOCTOR or ADMIN can discontinue orders."
        )

    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValueError("Discontinuation reason cannot be empty")

    medication_order.status = "DISCONTINUED"

    try:
        create_audit_log(
            db,
            user_id=discontinued_by,
            action="DISCONTINUE",
            entity_type="MEDICATION_ORDER",
            entity_id=medication_order.id,
            details=f"Order {medication_order.id} ({medication_order.medication_name}) discontinued: {clean_reason}",
        )
        db.commit()
        db.refresh(medication_order)
        return medication_order
    except Exception:
        db.rollback()
        raise


def dispense_medication_order(
    db: Session,
    medication_order_id: int,
    dispense_data: Any,
    pharmacist_id: int,
):
    medication_order = db.get(MedicationOrder, medication_order_id)
    if medication_order is None:
        raise ValueError("Medication order not found")

    if medication_order.status != "ACTIVE":
        raise ValueError(f"Cannot dispense or verify order with status {medication_order.status}")

    user = db.get(User, pharmacist_id)
    if user is None or not user.is_active:
        raise ValueError("Pharmacist healthcare worker is invalid or inactive")

    if user.role not in ("PHARMACIST", "ADMIN"):
        raise ValueError(
            f"User with role '{user.role}' cannot dispense medications. Only PHARMACIST or ADMIN can dispense."
        )

    medication_order.dispense_status = dispense_data.status
    medication_order.dispensed_by = pharmacist_id
    medication_order.dispensed_at = datetime.now(timezone.utc)
    if getattr(dispense_data, "pharmacy_notes", None) is not None:
        medication_order.pharmacy_notes = dispense_data.pharmacy_notes

    try:
        db.flush()
        notes_suffix = f" ({medication_order.pharmacy_notes})" if medication_order.pharmacy_notes else ""
        create_audit_log(
            db,
            user_id=pharmacist_id,
            action="DISPENSE",
            entity_type="MEDICATION_ORDER",
            entity_id=medication_order.id,
            details=(
                f"Medication order {medication_order.id} ({medication_order.medication_name}) "
                f"marked {medication_order.dispense_status}{notes_suffix}"
            ),
        )
        db.commit()
        db.refresh(medication_order)
        return medication_order
    except Exception:
        db.rollback()
        raise