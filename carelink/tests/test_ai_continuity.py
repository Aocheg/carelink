from datetime import date, datetime, timezone
import json
import pytest

from app.admissions.models import Admission
from app.ai.privacy import build_deidentified_clinical_context
from app.audit.service import get_audit_logs, verify_audit_trail
from app.clinical.models import ClinicalNote
from app.clinical.service import generate_handover_summary, get_unified_clinical_timeline
from app.facilities.models import Facility
from app.investigations.models import InvestigationOrder, InvestigationResult
from app.medications.models import MedicationOrder
from app.patients.models import Patient
from app.users.service import create_user
from app.users.tokens import create_access_token
from app.vitals.models import VitalSign
from app.wards.models import Bed, Ward


def _auth_headers(user):
    token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def ai_clinical_fixture(db):
    facility = Facility(name="CareLink AI Test Hospital", is_active=True)
    db.add(facility)
    db.flush()

    ward = Ward(facility_id=facility.id, name="Acute Medical Ward")
    db.add(ward)
    db.flush()

    bed = Bed(ward_id=ward.id, bed_number="AMW-01", status="OCCUPIED")
    db.add(bed)
    db.flush()

    doctor = create_user(
        db,
        username="ai.doctor",
        full_name="Dr. Ada Lovelace",
        role="DOCTOR",
        password="DoctorPassword123!",
    )
    nurse = create_user(
        db,
        username="ai.nurse",
        full_name="Nurse Florence",
        role="NURSE",
        password="NursePassword123!",
    )
    lab_staff = create_user(
        db,
        username="ai.lab",
        full_name="Lab Staff Bob",
        role="LABORATORY_STAFF",
        password="LabPassword123!",
    )

    patient = Patient(
        patient_number="CL-900001",
        full_name="Chidi Okonkwo",
        date_of_birth=date(1980, 6, 15),
        sex="Male",
        allergy_status="Penicillin",
        allergy_details="Anaphylaxis to Amoxicillin",
    )
    db.add(patient)
    db.flush()

    admission = Admission(
        admission_number="ADM-2026-900001",
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        admitted_by=doctor.id,
        admitted_at=datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc),
        source="A&E/Emergency",
        reason_for_admission="Community-acquired pneumonia with hypoxia",
        status="ACTIVE",
    )
    db.add(admission)
    db.flush()

    vital = VitalSign(
        admission_id=admission.id,
        recorded_by=nurse.id,
        recorded_at=datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc),
        systolic_bp=105,
        diastolic_bp=68,
        pulse=112,
        temperature=38.8,
        respiratory_rate=24,
        spo2=91.0,
        measurement_status="COMPLETE",
    )
    db.add(vital)

    med = MedicationOrder(
        admission_id=admission.id,
        medication_name="Azithromycin",
        dose="500 mg",
        route="IV",
        frequency="OD",
        start_date=date(2026, 11, 1),
        prescribed_by=doctor.id,
        status="ACTIVE",
        instructions="Infuse over 1 hour",
    )
    db.add(med)

    note = ClinicalNote(
        admission_id=admission.id,
        author_id=doctor.id,
        note_type="DOCTOR_REVIEW",
        content="Chidi Okonkwo reviewed with bibasal crackles and persistent fever.",
        plan="Continue IV Azithromycin, supplemental O2, and repeat CXR tomorrow.",
        created_at=datetime(2026, 11, 1, 11, 0, tzinfo=timezone.utc),
    )
    db.add(note)

    order = InvestigationOrder(
        admission_id=admission.id,
        test_name="Full Blood Count",
        category="HEMATOLOGY",
        ordered_by=doctor.id,
        ordered_at=datetime(2026, 11, 1, 9, 30, tzinfo=timezone.utc),
        urgency="URGENT",
        status="COMPLETED",
    )
    db.add(order)
    db.flush()

    result = InvestigationResult(
        investigation_order_id=order.id,
        recorded_by=lab_staff.id,
        recorded_at=datetime(2026, 11, 1, 11, 30, tzinfo=timezone.utc),
        result_value="WBC 16.4 x10^9/L",
        reference_range="4.0-11.0 x10^9/L",
        is_abnormal=True,
        critical_alert=False,
    )
    db.add(result)
    db.commit()

    return {
        "doctor": doctor,
        "nurse": nurse,
        "lab_staff": lab_staff,
        "patient": patient,
        "admission": admission,
    }


def test_privacy_redacts_direct_pii_from_ai_context(db, ai_clinical_fixture):
    admission = ai_clinical_fixture["admission"]
    handover = generate_handover_summary(db, admission.id)
    timeline = get_unified_clinical_timeline(db, admission.id)

    ctx = build_deidentified_clinical_context(handover, timeline)
    serialized = json.dumps(ctx, default=str)

    assert "Chidi" not in serialized
    assert "Okonkwo" not in serialized
    assert "CL-900001" not in serialized
    assert "ADM-2026-900001" not in serialized
    assert "[REDACTED]" in serialized
    assert ctx["patient_alias"] == f"INPATIENT-{admission.id}"
    assert ctx["news2_score"] is not None
    assert len(ctx["active_medications"]) == 1


def test_ai_handover_and_discharge_deterministic_fallback(client, db, ai_clinical_fixture, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "fallback")
    doctor = ai_clinical_fixture["doctor"]
    nurse = ai_clinical_fixture["nurse"]
    admission = ai_clinical_fixture["admission"]

    # Nurse can generate SBAR handover draft
    sbar_resp = client.post(
        f"/ai/handover-draft/{admission.id}",
        headers=_auth_headers(nurse),
    )
    assert sbar_resp.status_code == 200
    sbar = sbar_resp.json()
    assert sbar["admission_id"] == admission.id
    assert "S - Situation:" in sbar["draft_text"]
    assert "Azithromycin" in sbar["background"]
    assert sbar["metadata"]["mode"] == "deterministic_fallback"
    assert sbar["metadata"]["pii_redacted"] is True

    # Doctor can generate Discharge Summary draft
    disc_resp = client.post(
        f"/ai/discharge-draft/{admission.id}",
        headers=_auth_headers(doctor),
    )
    assert disc_resp.status_code == 200
    disc = disc_resp.json()
    assert disc["admission_id"] == admission.id
    assert "Azithromycin 500 mg" in disc["medication_reconciliation"][0]
    assert "pneumonia" in disc["draft_summary"].lower()
    assert disc["metadata"]["mode"] == "deterministic_fallback"

    # Chart Q&A returns grounded answer + citations
    qa_resp = client.post(
        f"/ai/chart-qa/{admission.id}",
        headers=_auth_headers(doctor),
        json={"question": "What are the latest vitals and active medications?"},
    )
    assert qa_resp.status_code == 200
    qa = qa_resp.json()
    assert "SpO2" in qa["answer"]
    assert "Azithromycin" in qa["answer"]
    assert len(qa["citations"]) >= 1

    # Audit trail records AI calls with intact SHA-256 chain
    logs = get_audit_logs(db, entity_type="ADMISSION", entity_id=admission.id)
    actions = {log.action for log in logs}
    assert "AI_HANDOVER_DRAFT" in actions
    assert "AI_DISCHARGE_DRAFT" in actions
    assert "AI_CHART_QA" in actions
    assert verify_audit_trail(db)["status"] == "VALID"


def test_ai_live_provider_openai_and_graceful_fallback(client, ai_clinical_fixture, monkeypatch):
    doctor = ai_clinical_fixture["doctor"]
    admission = ai_clinical_fixture["admission"]

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_MODEL", "gpt-4o-mini")

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    captured_prompts = []

    def fake_post(url, headers=None, json=None, timeout=None):
        captured_prompts.append(json)
        return FakeResponse(
            200,
            {
                "choices": [
                    {
                        "message": {
                            "content": '{"situation": "Adult male Day 0 pneumonia", "background": "Penicillin allergy, on IV Azithromycin", "assessment": "NEWS2 elevated with SpO2 91%", "recommendation": "Continue O2 and repeat CXR"}'
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr("app.ai.provider.httpx2.post", fake_post)

    live_resp = client.post(
        f"/ai/handover-draft/{admission.id}",
        headers=_auth_headers(doctor),
    )
    assert live_resp.status_code == 200
    data = live_resp.json()
    assert data["metadata"]["mode"] == "live"
    assert data["metadata"]["provider"] == "openai-compatible"
    assert data["situation"] == "Adult male Day 0 pneumonia"
    # Verify PII was scrubbed before sending to remote endpoint
    sent_text = json.dumps(captured_prompts[0])
    assert "Chidi Okonkwo" not in sent_text
    assert "CL-900001" not in sent_text

    # Now simulate upstream failure -> graceful deterministic fallback
    def failing_post(*args, **kwargs):
        return FakeResponse(503, {"error": "Service unavailable"})

    monkeypatch.setattr("app.ai.provider.httpx2.post", failing_post)
    fallback_resp = client.post(
        f"/ai/handover-draft/{admission.id}",
        headers=_auth_headers(doctor),
    )
    assert fallback_resp.status_code == 200
    assert fallback_resp.json()["metadata"]["mode"] == "deterministic_fallback"


def test_ai_endpoints_rbac_and_status(client, ai_clinical_fixture, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "fallback")
    nurse = ai_clinical_fixture["nurse"]
    lab_staff = ai_clinical_fixture["lab_staff"]
    admission = ai_clinical_fixture["admission"]

    # Unauthenticated -> 401
    assert client.get("/ai/status").status_code == 401
    assert client.post(f"/ai/handover-draft/{admission.id}").status_code == 401
    assert client.post(f"/ai/discharge-draft/{admission.id}").status_code == 401
    assert client.post(f"/ai/chart-qa/{admission.id}", json={"question": "Status?"}).status_code == 401

    # Nurse cannot draft discharge summary -> 403
    assert client.post(
        f"/ai/discharge-draft/{admission.id}",
        headers=_auth_headers(nurse),
    ).status_code == 403

    # Lab staff cannot draft SBAR handover -> 403
    assert client.post(
        f"/ai/handover-draft/{admission.id}",
        headers=_auth_headers(lab_staff),
    ).status_code == 403

    # Status endpoint hides secrets and reports configuration
    status_resp = client.get("/ai/status", headers=_auth_headers(nurse))
    assert status_resp.status_code == 200
    assert status_resp.json()["pii_redaction_enabled"] is True

    # Nonexistent admission -> 404
    assert client.post("/ai/handover-draft/999999", headers=_auth_headers(nurse)).status_code == 404
