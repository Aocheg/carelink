from app.admissions.service import create_admission, get_admission_by_id, generate_admission_number
from app.admissions.models import Admission
from app.admissions.schemas import AdmissionCreate
from app.patients.models import Patient
from app.patients.service import create_patient
from app.patients.schemas import PatientCreate
from app.facilities.models import Facility
from app.facilities.service import create_facility
from app.facilities.schemas import FacilityCreate
from app.wards.service import create_ward, create_bed
from app.wards.schemas import WardCreate, BedCreate
from app.users.service import create_user
from app.users.models import User
from app.wards.models import Ward, Bed
from app.audit.models import AuditLog


def test_create_admission(db):
    patient = create_patient(
        db,
        PatientCreate(
            full_name="Admission Test Patient",
            date_of_birth="1980-01-10",
            sex="Male",
            allergy_status="No known allergy",
        ),
    )

    facility = create_facility(
        db,
        FacilityCreate(
            name="Test Hospital",
        ),
    )

    ward = create_ward(
        db,
        WardCreate(
            facility_id=facility.id,
            name="Medical Ward",
        ),
    )

    bed = create_bed(
        db,
        BedCreate(
            ward_id=ward.id,
            bed_number="01",
        ),
    )

    user = create_user(
        db,
        username="test.nurse",
        full_name="Test Nurse",
        role="NURSE",
        password="TestPassword123",
    )

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Test admission",
        presenting_complaint="Test complaint",
        admitted_by=user.id,
    )

    admission = create_admission(db, admission_data)

    assert admission.id == 1
    assert admission.admission_number == "ADM-2026-000001"
    assert admission.patient_id == patient.id
    assert admission.ward_id == ward.id
    assert admission.bed_id == bed.id
    assert admission.status == "ACTIVE"

    db.refresh(bed)

    assert bed.status == "OCCUPIED"

def test_cannot_admit_patient_to_occupied_bed(db):
    patient_one = create_patient(
        db,
        PatientCreate(
            full_name="First Patient",
            date_of_birth="1980-01-10",
            sex="Male",
            allergy_status="No known allergy",
        ),
    )

    patient_two = create_patient(
        db,
        PatientCreate(
            full_name="Second Patient",
            date_of_birth="1985-02-20",
            sex="Female",
            allergy_status="No known allergy",
        ),
    )

    facility = create_facility(
        db,
        FacilityCreate(
            name="Test Hospital",
        ),
    )

    ward = create_ward(
        db,
        WardCreate(
            facility_id=facility.id,
            name="Medical Ward",
        ),
    )

    bed = create_bed(
        db,
        BedCreate(
            ward_id=ward.id,
            bed_number="01",
        ),
    )

    user = create_user(
        db,
        username="test.nurse",
        full_name="Test Nurse",
        role="NURSE",
        password="TestPassword123",
    )

    first_admission = AdmissionCreate(
        patient_id=patient_one.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="First admission",
        admitted_by=user.id,
    )

    create_admission(db, first_admission)

    second_admission = AdmissionCreate(
        patient_id=patient_two.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Second admission",
        admitted_by=user.id,
    )

    try:
        create_admission(db, second_admission)
        assert False, "Expected admission to fail because the bed is occupied"
    except ValueError as error:
        assert str(error) == "Selected bed is not available"


def test_cannot_use_bed_from_wrong_ward(db):
    patient = create_patient(
        db,
        PatientCreate(
            full_name="Wrong Ward Test Patient",
            date_of_birth="1990-03-15",
            sex="Male",
            allergy_status="No known allergy",
        ),
    )

    facility = create_facility(
        db,
        FacilityCreate(
            name="Test Hospital",
        ),
    )

    medical_ward = create_ward(
        db,
        WardCreate(
            facility_id=facility.id,
            name="Medical Ward",
        ),
    )

    surgical_ward = create_ward(
        db,
        WardCreate(
            facility_id=facility.id,
            name="Surgical Ward",
        ),
    )

    bed = create_bed(
        db,
        BedCreate(
            ward_id=surgical_ward.id,
            bed_number="01",
        ),
    )

    user = create_user(
        db,
        username="wrong.ward.nurse",
        full_name="Wrong Ward Nurse",
        role="NURSE",
        password="TestPassword123",
    )

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=medical_ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Wrong ward test",
        admitted_by=user.id,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected admission to fail because the bed belongs to another ward"
    except ValueError as error:
        assert str(error) == "Selected bed does not belong to selected ward"



def test_cannot_admit_nonexistent_patient(db):
    facility = create_facility(
        db,
        FacilityCreate(
            name="Test Hospital",
        ),
    )

    ward = create_ward(
        db,
        WardCreate(
            facility_id=facility.id,
            name="Medical Ward",
        ),
    )

    bed = create_bed(
        db,
        BedCreate(
            ward_id=ward.id,
            bed_number="01",
        ),
    )

    user = create_user(
        db,
        username="missing.patient.nurse",
        full_name="Missing Patient Nurse",
        role="NURSE",
        password="TestPassword123",
    )

    admission_data = AdmissionCreate(
        patient_id=999,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Nonexistent patient test",
        admitted_by=user.id,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected admission to fail because the patient does not exist"
    except ValueError as error:
        assert str(error) == "Patient not found"


def test_cannot_admit_to_nonexistent_ward(db):
    patient = Patient(
        full_name="Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Test Facility"
    )
    db.add(facility)

    bed = Bed(
        ward_id=999,
        bed_number="01",
        status="AVAILABLE",
    )
    db.add(bed)

    user = User(
        username="test.nurse",
        password_hash="test",
        full_name="Test Nurse",
        role="NURSE",
    )
    db.add(user)

    db.commit()

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=999,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Test reason",
        admitted_by=user.id,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert str(error) == "Ward not found"



def test_cannot_admit_to_nonexistent_bed(db):
    patient = Patient(
        full_name="Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Test Facility"
    )
    db.add(facility)

    ward = Ward(
        facility_id=1,
        name="Medical Ward",
    )
    db.add(ward)

    user = User(
        username="test.nurse",
        password_hash="test",
        full_name="Test Nurse",
        role="NURSE",
    )
    db.add(user)

    db.commit()

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=999,
        source="A&E/Emergency",
        reason_for_admission="Test reason",
        admitted_by=user.id,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert str(error) == "Bed not found"


def test_cannot_admit_with_nonexistent_user(db):
    patient = Patient(
        full_name="Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Test Facility"
    )
    db.add(facility)

    ward = Ward(
        facility_id=1,
        name="Medical Ward",
    )
    db.add(ward)

    bed = Bed(
        ward_id=1,
        bed_number="01",
        status="AVAILABLE",
    )
    db.add(bed)

    db.commit()

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Test reason",
        admitted_by=999,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert str(error) == "Admitting healthcare worker not found"

def test_cannot_admit_with_inactive_user(db):
    patient = Patient(
        full_name="Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Test Facility"
    )
    db.add(facility)

    ward = Ward(
        facility_id=1,
        name="Medical Ward",
    )
    db.add(ward)

    bed = Bed(
        ward_id=1,
        bed_number="01",
        status="AVAILABLE",
    )
    db.add(bed)

    user = User(
        username="inactive.nurse",
        password_hash="test",
        full_name="Inactive Nurse",
        role="NURSE",
        is_active=False,
    )
    db.add(user)

    db.commit()

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Test reason",
        admitted_by=user.id,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert str(error) == "Admitting healthcare worker is inactive"
    
def test_successful_admission_creates_audit_log(db):
    patient = Patient(
        full_name="Audit Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Audit Test Facility"
    )
    db.add(facility)

    ward = Ward(
        facility_id=1,
        name="Medical Ward",
    )
    db.add(ward)

    bed = Bed(
        ward_id=1,
        bed_number="01",
        status="AVAILABLE",
    )
    db.add(bed)

    user = User(
        username="audit.nurse",
        password_hash="test",
        full_name="Audit Nurse",
        role="NURSE",
    )
    db.add(user)

    db.commit()

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Audit test admission",
        admitted_by=user.id,
    )

    admission = create_admission(db, admission_data)

    audit_log = db.query(AuditLog).filter(
        AuditLog.entity_type == "ADMISSION",
        AuditLog.entity_id == admission.id,
    ).first()

    assert audit_log is not None
    assert audit_log.user_id == user.id
    assert audit_log.action == "CREATE"
    assert audit_log.details == f"Admission {admission.admission_number} created"


def test_get_admission_by_id(db):
    patient = Patient(
        full_name="Retrieve Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Retrieve Test Facility"
    )
    db.add(facility)

    ward = Ward(
        facility_id=1,
        name="Medical Ward",
    )
    db.add(ward)

    bed = Bed(
        ward_id=1,
        bed_number="01",
        status="AVAILABLE",
    )
    db.add(bed)

    user = User(
        username="retrieve.nurse",
        password_hash="test",
        full_name="Retrieve Nurse",
        role="NURSE",
    )
    db.add(user)

    db.commit()

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Retrieval test admission",
        admitted_by=user.id,
    )

    created_admission = create_admission(db, admission_data)

    retrieved_admission = get_admission_by_id(
        db,
        created_admission.id,
    )

    assert retrieved_admission is not None
    assert retrieved_admission.id == created_admission.id
    assert retrieved_admission.admission_number == created_admission.admission_number
    assert retrieved_admission.patient_id == patient.id
    assert retrieved_admission.ward_id == ward.id
    assert retrieved_admission.bed_id == bed.id
    assert retrieved_admission.status == "ACTIVE"

def test_admission_rolls_back_when_audit_creation_fails(db, monkeypatch):
    patient = Patient(
        full_name="Rollback Test Patient",
        patient_number="CL-000001",
        allergy_status="No known allergy",
    )
    db.add(patient)

    facility = Facility(
        name="Rollback Test Facility"
    )
    db.add(facility)

    ward = Ward(
        facility_id=1,
        name="Medical Ward",
    )
    db.add(ward)

    bed = Bed(
        ward_id=1,
        bed_number="01",
        status="AVAILABLE",
    )
    db.add(bed)

    user = User(
        username="rollback.nurse",
        password_hash="test",
        full_name="Rollback Nurse",
        role="NURSE",
    )
    db.add(user)

    db.commit()

    def failing_audit_log(*args, **kwargs):
        raise RuntimeError("Audit creation failed")

    monkeypatch.setattr(
        "app.admissions.service.create_audit_log",
        failing_audit_log,
    )

    admission_data = AdmissionCreate(
        patient_id=patient.id,
        ward_id=ward.id,
        bed_id=bed.id,
        source="A&E/Emergency",
        reason_for_admission="Rollback test admission",
        admitted_by=user.id,
    )

    try:
        create_admission(db, admission_data)
        assert False, "Expected RuntimeError"
    except RuntimeError as error:
        assert str(error) == "Audit creation failed"

    admissions = db.query(Admission).all()
    assert len(admissions) == 0

    db.refresh(bed)
    assert bed.status == "AVAILABLE"


def test_generate_admission_number(db):
    first_number = generate_admission_number(db)

    assert first_number == "ADM-2026-000001"


def test_generate_multiple_admission_numbers(db):
    first_number = generate_admission_number(db)

    first_admission = Admission(
        admission_number=first_number,
        patient_id=1,
        ward_id=1,
        bed_id=1,
        source="A&E/Emergency",
        reason_for_admission="Test admission",
        admitted_by=1,
    )

    db.add(first_admission)
    db.commit()

    second_number = generate_admission_number(db)

    assert first_number == "ADM-2026-000001"
    assert second_number == "ADM-2026-000002"


def test_admission_numbers_are_unique(db):
    first_number = generate_admission_number(db)

    first_admission = Admission(
        admission_number=first_number,
        patient_id=1,
        ward_id=1,
        bed_id=1,
        source="A&E/Emergency",
        reason_for_admission="First test admission",
        admitted_by=1,
    )

    db.add(first_admission)
    db.commit()

    second_number = generate_admission_number(db)

    second_admission = Admission(
        admission_number=second_number,
        patient_id=1,
        ward_id=1,
        bed_id=2,
        source="Doctor's office/Clinic",
        reason_for_admission="Second test admission",
        admitted_by=1,
    )

    db.add(second_admission)
    db.commit()

    assert first_admission.admission_number != second_admission.admission_number
    assert first_admission.admission_number == "ADM-2026-000001"
    assert second_admission.admission_number == "ADM-2026-000002"


def test_transfer_admission_swaps_beds_and_logs_audit(client, db):
    from app.users.tokens import create_access_token

    patient = create_patient(
        db,
        PatientCreate(full_name="Transfer Patient", allergy_status="NO_KNOWN_ALLERGIES"),
    )
    facility = create_facility(db, FacilityCreate(name="Transfer Hospital"))
    ward_a = create_ward(db, WardCreate(facility_id=facility.id, name="Ward A"))
    ward_b = create_ward(db, WardCreate(facility_id=facility.id, name="Ward B"))
    bed_a1 = create_bed(db, BedCreate(ward_id=ward_a.id, bed_number="A-01"))
    bed_b1 = create_bed(db, BedCreate(ward_id=ward_b.id, bed_number="B-01"))
    bed_b2 = create_bed(db, BedCreate(ward_id=ward_b.id, bed_number="B-02"))

    nurse = create_user(
        db,
        username="trans.nurse",
        full_name="Transfer Nurse",
        role="NURSE",
        password="NursePassword123!",
    )
    pharmacist = create_user(
        db,
        username="trans.pharm",
        full_name="Transfer Pharmacist",
        role="PHARMACIST",
        password="PharmPassword123!",
    )

    admission = create_admission(
        db,
        AdmissionCreate(
            patient_id=patient.id,
            ward_id=ward_a.id,
            bed_id=bed_a1.id,
            source="A&E/Emergency",
            reason_for_admission="Observation",
            admitted_by=nurse.id,
        ),
    )

    # Occupy bed_b2 so we can test occupied target rejection
    bed_b2.status = "OCCUPIED"
    db.commit()

    nurse_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=nurse.id, username=nurse.username, role=nurse.role)}"
    }
    pharm_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=pharmacist.id, username=pharmacist.username, role=pharmacist.role)}"
    }

    # Pharmacist cannot transfer -> 403
    assert client.post(
        f"/admissions/{admission.id}/transfer",
        headers=pharm_headers,
        json={"target_bed_id": bed_b1.id, "target_ward_id": ward_b.id},
    ).status_code == 403

    # Occupied target bed rejected -> 400
    assert client.post(
        f"/admissions/{admission.id}/transfer",
        headers=nurse_headers,
        json={"target_bed_id": bed_b2.id, "target_ward_id": ward_b.id},
    ).status_code == 400

    # Valid transfer -> 200 and atomic bed swap
    resp = client.post(
        f"/admissions/{admission.id}/transfer",
        headers=nurse_headers,
        json={"target_bed_id": bed_b1.id, "target_ward_id": ward_b.id, "reason": "Step-down transfer"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ward_id"] == ward_b.id
    assert data["bed_id"] == bed_b1.id

    db.refresh(bed_a1)
    db.refresh(bed_b1)
    assert bed_a1.status == "AVAILABLE"
    assert bed_b1.status == "OCCUPIED"

    audit = db.query(AuditLog).filter(
        AuditLog.entity_type == "ADMISSION",
        AuditLog.entity_id == admission.id,
        AuditLog.action == "TRANSFER",
    ).first()
    assert audit is not None


def test_patch_admission_updates_assessments(client, db):
    from app.users.tokens import create_access_token

    patient = create_patient(
        db,
        PatientCreate(full_name="Assess Patient", allergy_status="NO_KNOWN_ALLERGIES"),
    )
    facility = create_facility(db, FacilityCreate(name="Assess Hospital"))
    ward = create_ward(db, WardCreate(facility_id=facility.id, name="Medical Ward"))
    bed = create_bed(db, BedCreate(ward_id=ward.id, bed_number="M-01"))
    doctor = create_user(
        db,
        username="assess.doc",
        full_name="Dr. Assess",
        role="DOCTOR",
        password="DoctorPassword123!",
    )
    admission = create_admission(
        db,
        AdmissionCreate(
            patient_id=patient.id,
            ward_id=ward.id,
            bed_id=bed.id,
            source="A&E/Emergency",
            reason_for_admission="Chest pain",
            admitted_by=doctor.id,
        ),
    )

    doc_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=doctor.id, username=doctor.username, role=doctor.role)}"
    }
    resp = client.patch(
        f"/admissions/{admission.id}",
        headers=doc_headers,
        json={"doctor_assessment": "Troponin negative, continue telemetry"},
    )
    assert resp.status_code == 200
    assert resp.json()["doctor_assessment"] == "Troponin negative, continue telemetry"
