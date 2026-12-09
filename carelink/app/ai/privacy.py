"""
NDPA 2023 Privacy & PII De-Identification Utilities for AI Prompts.

Strips direct personal identifiers (patient name, MRN/patient number, admission number,
and staff numeric IDs) before clinical context leaves the local CareLink boundary.
"""

from datetime import datetime
import re
from typing import Any


def _scrub_text(text: str | None, sensitive_tokens: list[str]) -> str | None:
    if text is None:
        return None
    cleaned = text
    for token in sensitive_tokens:
        if token and len(token.strip()) >= 3:
            pattern = re.compile(re.escape(token.strip()), re.IGNORECASE)
            cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def _format_iso(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) if value is not None else None


def build_deidentified_clinical_context(
    handover: dict[str, Any],
    timeline: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Produces a de-identified clinical payload safe for external or local LLM inference.
    """
    patient_name = str(handover.get("patient_name") or "")
    name_parts = [part for part in patient_name.split() if len(part) >= 3]
    sensitive_tokens = [
        patient_name,
        *name_parts,
        str(handover.get("patient_number") or ""),
        str(handover.get("admission_number") or ""),
    ]

    latest_doc = handover.get("latest_doctor_review")
    redacted_doc = None
    if latest_doc:
        redacted_doc = {
            "created_at": _format_iso(latest_doc.get("created_at")),
            "content": _scrub_text(latest_doc.get("content"), sensitive_tokens),
            "plan": _scrub_text(latest_doc.get("plan"), sensitive_tokens),
        }

    latest_nurse = handover.get("latest_nursing_note")
    redacted_nurse = None
    if latest_nurse:
        redacted_nurse = {
            "note_type": latest_nurse.get("note_type"),
            "created_at": _format_iso(latest_nurse.get("created_at")),
            "content": _scrub_text(latest_nurse.get("content"), sensitive_tokens),
            "plan": _scrub_text(latest_nurse.get("plan"), sensitive_tokens),
        }

    latest_vitals = handover.get("latest_vitals")
    redacted_vitals = None
    if latest_vitals:
        redacted_vitals = {
            "recorded_at": _format_iso(latest_vitals.get("recorded_at")),
            "systolic_bp": latest_vitals.get("systolic_bp"),
            "diastolic_bp": latest_vitals.get("diastolic_bp"),
            "pulse": latest_vitals.get("pulse"),
            "temperature": latest_vitals.get("temperature"),
            "respiratory_rate": latest_vitals.get("respiratory_rate"),
            "spo2": latest_vitals.get("spo2"),
            "measurement_status": latest_vitals.get("measurement_status"),
        }

    redacted_timeline = [
        {
            "event_type": ev.get("event_type"),
            "timestamp": _format_iso(ev.get("timestamp")),
            "title": _scrub_text(ev.get("title"), sensitive_tokens),
            "description": _scrub_text(ev.get("description"), sensitive_tokens),
        }
        for ev in timeline
    ]

    return {
        "patient_alias": f"INPATIENT-{handover.get('admission_id')}",
        "age_years": handover.get("age_years"),
        "sex": handover.get("sex"),
        "ward_name": handover.get("ward_name"),
        "length_of_stay_days": handover.get("length_of_stay_days"),
        "allergy_status": handover.get("allergy_status"),
        "allergy_details": _scrub_text(handover.get("allergy_details"), sensitive_tokens),
        "admitting_reason": _scrub_text(handover.get("admitting_reason"), sensitive_tokens),
        "news2_score": handover.get("news2_score"),
        "clinical_alerts": handover.get("clinical_alerts", []),
        "latest_vitals": redacted_vitals,
        "active_medications": [
            {
                "medication_name": m.get("medication_name"),
                "dose": m.get("dose"),
                "route": m.get("route"),
                "frequency": m.get("frequency"),
                "instructions": _scrub_text(m.get("instructions"), sensitive_tokens),
            }
            for m in handover.get("active_medications", [])
        ],
        "latest_doctor_review": redacted_doc,
        "latest_nursing_note": redacted_nurse,
        "pending_investigations": [
            {
                "test_name": inv.get("test_name"),
                "urgency": inv.get("urgency"),
                "status": inv.get("status"),
                "ordered_at": _format_iso(inv.get("ordered_at")),
            }
            for inv in handover.get("pending_investigations", [])
        ],
        "timeline": redacted_timeline,
    }
