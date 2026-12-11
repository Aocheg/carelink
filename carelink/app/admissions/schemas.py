from datetime import datetime

from pydantic import BaseModel, Field


class AdmissionCreate(BaseModel):
    patient_id: int
    ward_id: int | None = None
    bed_id: int
    source: str = "A&E/Emergency"
    reason_for_admission: str | None = None
    presenting_complaint: str | None = None
    patient_account: str | None = None
    doctor_assessment: str | None = None
    nursing_assessment: str | None = None
    nursing_diagnosis: str | None = None
    admitted_by: int | None = None


class AdmissionDischarge(BaseModel):
    discharged_by: int
    discharge_summary: str


class AdmissionUpdate(BaseModel):
    reason_for_admission: str | None = Field(default=None, max_length=500)
    presenting_complaint: str | None = Field(default=None, max_length=500)
    patient_account: str | None = Field(default=None, max_length=1000)
    doctor_assessment: str | None = Field(default=None, max_length=2000)
    nursing_assessment: str | None = Field(default=None, max_length=2000)
    nursing_diagnosis: str | None = Field(default=None, max_length=2000)


class AdmissionTransfer(BaseModel):
    target_bed_id: int = Field(gt=0)
    target_ward_id: int | None = Field(default=None, gt=0)
    reason: str | None = Field(default=None, max_length=500)


class AdmissionResponse(BaseModel):
    id: int
    admission_number: str
    patient_id: int
    ward_id: int
    bed_id: int
    admitted_at: datetime
    source: str
    reason_for_admission: str
    presenting_complaint: str | None
    patient_account: str | None
    doctor_assessment: str | None
    nursing_assessment: str | None
    nursing_diagnosis: str | None
    admitted_by: int
    status: str
    discharged_at: datetime | None = None
    discharge_summary: str | None = None
    discharged_by: int | None = None