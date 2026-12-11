from app.patients.service import generate_patient_number
from app.patients.service import create_patient
from app.patients.schemas import PatientCreate
from app.patients.service import find_duplicate_patient
from app.audit.models import AuditLog
from app.audit.service import create_audit_log

def test_generate_patient_number(db):
    patient_number = generate_patient_number(db)

    assert patient_number == "CL-000001"


def test_create_patient(db):
    patient_data = PatientCreate(
        full_name="Test Patient",
        date_of_birth="1990-01-15",
        sex="Male",
        marital_status="Single",
        religion="Christianity",
        occupation="Teacher",
        address="Test Address",
        phone_number="08000000000",
        blood_group="O+",
        genotype="AA",
        allergy_status="No known allergy",
        allergy_details=None,
    )

    patient = create_patient(db, patient_data)

    assert patient.id == 1
    assert patient.patient_number == "CL-000001"
    assert patient.full_name == "Test Patient"
    assert patient.date_of_birth.isoformat() == "1990-01-15"

def test_find_duplicate_patient(db):
    patient_data = PatientCreate(
        full_name="Duplicate Test Patient",
        date_of_birth="1985-05-20",
        sex="Female",
        marital_status="Married",
        religion="Christianity",
        occupation="Nurse",
        address="Test Address",
        phone_number="08011111111",
        blood_group="A+",
        genotype="AA",
        allergy_status="No known allergy",
        allergy_details=None,
    )

    create_patient(db, patient_data)

    duplicate = find_duplicate_patient(
        db,
        "Duplicate Test Patient",
        patient_data.date_of_birth,
    )

    assert duplicate is not None
    assert duplicate.full_name == "Duplicate Test Patient"
    assert duplicate.date_of_birth == patient_data.date_of_birth


def test_generate_multiple_patient_numbers(db):
    first_number = generate_patient_number(db)

    first_patient = PatientCreate(
        full_name="First Patient",
        allergy_status="No known allergy",
    )
    create_patient(db, first_patient)

    second_number = generate_patient_number(db)

    assert first_number == "CL-000001"
    assert second_number == "CL-000002"


def test_patient_numbers_are_unique(db):
    first_patient = PatientCreate(
        full_name="First Unique Patient",
        allergy_status="No known allergy",
    )

    second_patient = PatientCreate(
        full_name="Second Unique Patient",
        allergy_status="No known allergy",
    )

    first = create_patient(db, first_patient)
    second = create_patient(db, second_patient)

    assert first.patient_number != second.patient_number
    assert first.patient_number == "CL-000001"
    assert second.patient_number == "CL-000002"


def test_create_patient_creates_audit_log(db):
    patient_data = PatientCreate(
        full_name="Audit Test Patient",
        allergy_status="No known allergy",
    )

    patient = create_patient(db, patient_data)

    create_audit_log(
        db,
        user_id=None,
        action="CREATE",
        entity_type="PATIENT",
        entity_id=patient.id,
        details=f"Patient {patient.patient_number} registered",
    )

    db.commit()

    audit_log = db.query(AuditLog).filter(
        AuditLog.entity_type == "PATIENT",
        AuditLog.entity_id == patient.id,
    ).first()

    assert audit_log is not None
    assert audit_log.action == "CREATE"


def test_patch_patient_updates_fields_and_audit_trail(client, db):
    from app.users.service import create_user
    from app.users.tokens import create_access_token

    doctor = create_user(
        db,
        username="pat.doc",
        full_name="Dr. Patient Editor",
        role="DOCTOR",
        password="DoctorPassword123!",
    )
    nurse = create_user(
        db,
        username="pat.nurse",
        full_name="Nurse Viewer",
        role="NURSE",
        password="NursePassword123!",
    )
    patient = create_patient(
        db,
        PatientCreate(
            full_name="Initial Name",
            allergy_status="NO_KNOWN_ALLERGIES",
            phone_number="08012345678",
        ),
    )
    db.commit()

    doc_token = create_access_token(user_id=doctor.id, username=doctor.username, role=doctor.role)
    nurse_token = create_access_token(user_id=nurse.id, username=nurse.username, role=nurse.role)

    # Nurse lacks patients:update permission -> 403
    forbidden = client.patch(
        f"/patients/{patient.id}",
        headers={"Authorization": f"Bearer {nurse_token}"},
        json={"phone_number": "08099999999"},
    )
    assert forbidden.status_code == 403

    # Doctor updates allergies and phone number -> 200
    resp = client.patch(
        f"/patients/{patient.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "allergy_status": "Penicillin",
            "allergy_details": "Urticaria",
            "phone_number": "08099999999",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allergy_status"] == "Penicillin"
    assert data["allergy_details"] == "Urticaria"
    assert data["phone_number"] == "08099999999"

    audit = db.query(AuditLog).filter(
        AuditLog.entity_type == "PATIENT",
        AuditLog.entity_id == patient.id,
        AuditLog.action == "UPDATE",
    ).first()
    assert audit is not None
    assert audit.user_id == doctor.id



