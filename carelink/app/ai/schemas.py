from datetime import datetime
from pydantic import BaseModel, Field


class AIDraftMetadata(BaseModel):
    provider: str
    model: str
    mode: str
    pii_redacted: bool = True
    generated_at: datetime
    disclaimer: str = (
        "Advisory AI draft for clinician review. Verify against the patient chart "
        "before clinical sign-off or documenting permanent orders."
    )


class HandoverDraftResponse(BaseModel):
    admission_id: int
    admission_number: str
    situation: str
    background: str
    assessment: str
    recommendation: str
    draft_text: str
    metadata: AIDraftMetadata


class DischargeDraftResponse(BaseModel):
    admission_id: int
    admission_number: str
    draft_summary: str
    follow_up_instructions: str
    medication_reconciliation: list[str]
    metadata: AIDraftMetadata


class ChartQARequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class ChartQACitation(BaseModel):
    event_type: str
    timestamp: datetime
    title: str


class ChartQAResponse(BaseModel):
    admission_id: int
    admission_number: str
    question: str
    answer: str
    citations: list[ChartQACitation]
    metadata: AIDraftMetadata


class AIStatusResponse(BaseModel):
    service: str = "CareLinkAICoPilot"
    configured_provider: str
    model: str
    live_inference_enabled: bool
    pii_redaction_enabled: bool = True
