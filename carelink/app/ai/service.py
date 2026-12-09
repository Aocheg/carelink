"""
CareLink AI Clinical Continuity Service.

Provides human-in-the-loop clinical drafting & chart synthesis:
- SBAR shift handover narrative drafting
- Discharge summary & medication reconciliation drafting
- Longitudinal chart Q&A with timeline citations

All clinical contexts are PII-redacted prior to inference and every AI
invocation is recorded in the SHA-256 chained audit ledger.
"""

from datetime import datetime, timezone
import json
from typing import Any

from sqlalchemy.orm import Session

from app.ai.privacy import build_deidentified_clinical_context
from app.ai.provider import LLMConfig, get_llm_config, request_structured_completion
from app.ai.schemas import (
    AIDraftMetadata,
    ChartQACitation,
    ChartQAResponse,
    DischargeDraftResponse,
    HandoverDraftResponse,
)
from app.audit.service import create_audit_log
from app.clinical.service import generate_handover_summary, get_unified_clinical_timeline


def _build_metadata(config: LLMConfig, mode: str) -> AIDraftMetadata:
    return AIDraftMetadata(
        provider=config.provider if mode == "live" else "carelink-deterministic",
        model=config.model if mode == "live" else "clinical-rules-v1",
        mode=mode,
        pii_redacted=True,
        generated_at=datetime.now(timezone.utc),
    )


def _deterministic_sbar_fallback(ctx: dict[str, Any]) -> dict[str, str]:
    age = f"{ctx['age_years']}y" if ctx.get("age_years") is not None else "Adult"
    sex = ctx.get("sex") or "Unspecified sex"
    ward = ctx.get("ward_name") or "Inpatient Ward"
    los = ctx.get("length_of_stay_days", 0)
    reason = ctx.get("admitting_reason") or "Inpatient observation"

    situation = (
        f"{age} {sex} inpatient in {ward} (Day {los} of admission) "
        f"admitted for: {reason}."
    )

    allergies = ctx.get("allergy_details") or ctx.get("allergy_status") or "No known allergies"
    meds = ctx.get("active_medications") or []
    med_str = (
        ", ".join(f"{m['medication_name']} {m['dose']} {m['route']} {m['frequency']}" for m in meds)
        if meds
        else "No active inpatient medications"
    )
    doc_review = ctx.get("latest_doctor_review")
    doc_str = doc_review["content"] if doc_review else "No doctor review recorded yet"
    background = f"Allergies: {allergies}. Active meds: {med_str}. Latest doctor note: {doc_str}."

    news2 = ctx.get("news2_score")
    vitals = ctx.get("latest_vitals")
    alerts = ctx.get("clinical_alerts") or []
    if vitals:
        bp = f"{vitals['systolic_bp']}/{vitals['diastolic_bp']} mmHg" if vitals.get("systolic_bp") else "N/A"
        vitals_str = (
            f"BP {bp}, HR {vitals.get('pulse') or '-'} bpm, "
            f"RR {vitals.get('respiratory_rate') or '-'}/min, "
            f"SpO2 {vitals.get('spo2') or '-'}%, Temp {vitals.get('temperature') or '-'}°C"
        )
    else:
        vitals_str = "No vital signs recorded"
    alert_str = (
        "; ".join(f"{a['severity']}: {a['message']}" for a in alerts)
        if alerts
        else "No active physiological red-flag alerts"
    )
    assessment = f"Latest vitals: {vitals_str}. NEWS2 score: {news2 if news2 is not None else 'N/A'}. Alerts: {alert_str}."

    rec_parts: list[str] = []
    if news2 is not None and news2 >= 7:
        rec_parts.append("Immediate senior medical review and continuous monitoring required (NEWS2 >= 7).")
    elif news2 is not None and news2 >= 5:
        rec_parts.append("Urgent clinician review within 30 minutes and repeat observations (NEWS2 >= 5).")
    else:
        rec_parts.append("Continue routine ward observations and scheduled therapy.")

    if doc_review and doc_review.get("plan"):
        rec_parts.append(f"Doctor plan: {doc_review['plan']}")
    pending_labs = ctx.get("pending_investigations") or []
    if pending_labs:
        lab_names = ", ".join(f"{p['test_name']} ({p['urgency']})" for p in pending_labs)
        rec_parts.append(f"Follow up pending investigations: {lab_names}.")

    recommendation = " ".join(rec_parts)
    return {
        "situation": situation,
        "background": background,
        "assessment": assessment,
        "recommendation": recommendation,
    }


def _deterministic_discharge_fallback(ctx: dict[str, Any]) -> dict[str, Any]:
    age = f"{ctx['age_years']}-year-old" if ctx.get("age_years") is not None else "Adult"
    sex = ctx.get("sex") or "patient"
    ward = ctx.get("ward_name") or "inpatient ward"
    los = ctx.get("length_of_stay_days", 0)
    reason = ctx.get("admitting_reason") or "inpatient management"

    timeline = ctx.get("timeline") or []
    critical_results = [
        ev["description"]
        for ev in timeline
        if ev.get("event_type") == "INVESTIGATION_RESULT"
    ]
    doc_review = ctx.get("latest_doctor_review")

    summary_parts = [
        f"Clinical Course: {age} {sex} managed in {ward} for {los} day(s) following admission for {reason}."
    ]
    if doc_review:
        summary_parts.append(f"Latest clinical review: {doc_review['content']}")
    if critical_results:
        summary_parts.append(f"Key investigation findings: {'; '.join(critical_results[:3])}.")
    if ctx.get("news2_score") is not None:
        summary_parts.append(f"Most recent inpatient NEWS2 score prior to discharge: {ctx['news2_score']}.")

    med_reconciliation = [
        f"{m['medication_name']} {m['dose']} ({m['route']}, {m['frequency']})"
        + (f" - {m['instructions']}" if m.get("instructions") else "")
        for m in (ctx.get("active_medications") or [])
    ]

    follow_up_parts = ["Attend outpatient follow-up clinic review as scheduled and monitor for symptom recurrence."]
    if ctx.get("pending_investigations"):
        pending_str = ", ".join(p["test_name"] for p in ctx["pending_investigations"])
        follow_up_parts.append(f"Pending investigation results to review: {pending_str}.")
    if doc_review and doc_review.get("plan"):
        follow_up_parts.append(f"Care plan instructions: {doc_review['plan']}")

    return {
        "draft_summary": " ".join(summary_parts),
        "follow_up_instructions": " ".join(follow_up_parts),
        "medication_reconciliation": med_reconciliation,
    }


def _select_relevant_citations(
    timeline: list[dict[str, Any]],
    question: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    keywords = {w.strip(".,?!:;").lower() for w in question.split() if len(w.strip(".,?!:;")) >= 3}
    scored: list[tuple[int, dict[str, Any]]] = []
    for ev in timeline:
        haystack = f"{ev.get('event_type', '')} {ev.get('title', '')} {ev.get('description', '')}".lower()
        overlap = sum(1 for kw in keywords if kw in haystack)
        scored.append((overlap, ev))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected = [ev for score, ev in scored if score > 0][:limit]
    if not selected:
        selected = timeline[-limit:]
    return selected


def _deterministic_qa_fallback(ctx: dict[str, Any], question: str) -> str:
    q = question.lower()
    parts: list[str] = []

    if any(k in q for k in ("vital", "news2", "bp", "blood pressure", "spo2", "oxygen", "temp", "pulse", "stable", "risk")):
        v = ctx.get("latest_vitals")
        if v:
            parts.append(
                f"Latest vitals: BP {v.get('systolic_bp')}/{v.get('diastolic_bp')} mmHg, "
                f"HR {v.get('pulse')} bpm, RR {v.get('respiratory_rate')}/min, "
                f"SpO2 {v.get('spo2')}%, Temp {v.get('temperature')}°C (NEWS2: {ctx.get('news2_score')})."
            )
        else:
            parts.append("No vital signs have been recorded for this admission yet.")

    if any(k in q for k in ("med", "drug", "prescri", "allerg", "antibiotic", "dose")):
        meds = ctx.get("active_medications") or []
        med_text = ", ".join(f"{m['medication_name']} {m['dose']} {m['route']} {m['frequency']}" for m in meds) if meds else "None"
        parts.append(f"Allergy status: {ctx.get('allergy_details') or ctx.get('allergy_status')}. Active medications: {med_text}.")

    if any(k in q for k in ("lab", "test", "investigat", "result", "pending")):
        pending = ctx.get("pending_investigations") or []
        results = [ev for ev in (ctx.get("timeline") or []) if ev.get("event_type") == "INVESTIGATION_RESULT"]
        if pending:
            parts.append("Pending investigations: " + ", ".join(f"{p['test_name']} ({p['urgency']})" for p in pending) + ".")
        if results:
            parts.append("Completed results: " + "; ".join(r["description"] for r in results[-3:]) + ".")
        if not pending and not results:
            parts.append("No investigation orders or results are recorded.")

    if not parts:
        doc = ctx.get("latest_doctor_review")
        parts.append(
            f"Admission for {ctx.get('admitting_reason')} in {ctx.get('ward_name')} "
            f"(NEWS2: {ctx.get('news2_score')})."
        )
        if doc:
            parts.append(f"Latest doctor review: {doc['content']}")
        if ctx.get("active_medications"):
            parts.append(f"Active medications count: {len(ctx['active_medications'])}.")

    return " ".join(parts)


def draft_sbar_handover(
    db: Session,
    admission_id: int,
    actor_user_id: int,
) -> HandoverDraftResponse:
    handover = generate_handover_summary(db, admission_id)
    timeline = get_unified_clinical_timeline(db, admission_id)
    deidentified = build_deidentified_clinical_context(handover, timeline)

    system_prompt = (
        "You are a hospital clinical continuity assistant. Given a de-identified inpatient chart, "
        "return ONLY valid JSON with keys: 'situation', 'background', 'assessment', 'recommendation'. "
        "Be concise, factual, clinically precise, and never invent measurements or medications."
    )
    user_prompt = (
        "Draft a structured SBAR shift handover from this de-identified patient record:\n"
        + json.dumps(deidentified, default=str)
    )

    llm_json, config, mode = request_structured_completion(system_prompt, user_prompt)
    fallback = _deterministic_sbar_fallback(deidentified)

    situation = str((llm_json or {}).get("situation") or fallback["situation"])
    background = str((llm_json or {}).get("background") or fallback["background"])
    assessment = str((llm_json or {}).get("assessment") or fallback["assessment"])
    recommendation = str((llm_json or {}).get("recommendation") or fallback["recommendation"])
    draft_text = (
        f"S - Situation: {situation}\n"
        f"B - Background: {background}\n"
        f"A - Assessment: {assessment}\n"
        f"R - Recommendation: {recommendation}"
    )

    metadata = _build_metadata(config, mode)
    create_audit_log(
        db=db,
        user_id=actor_user_id,
        action="AI_HANDOVER_DRAFT",
        entity_type="ADMISSION",
        entity_id=admission_id,
        details=f"Generated SBAR handover draft via {metadata.provider} ({metadata.mode})",
    )
    db.commit()

    return HandoverDraftResponse(
        admission_id=admission_id,
        admission_number=handover["admission_number"],
        situation=situation,
        background=background,
        assessment=assessment,
        recommendation=recommendation,
        draft_text=draft_text,
        metadata=metadata,
    )


def draft_discharge_summary(
    db: Session,
    admission_id: int,
    actor_user_id: int,
) -> DischargeDraftResponse:
    handover = generate_handover_summary(db, admission_id)
    timeline = get_unified_clinical_timeline(db, admission_id)
    deidentified = build_deidentified_clinical_context(handover, timeline)

    system_prompt = (
        "You are a hospital clinical documentation assistant. Given a de-identified inpatient chart, "
        "return ONLY valid JSON with keys: 'draft_summary' (string), 'follow_up_instructions' (string), "
        "and 'medication_reconciliation' (list of strings). Only state facts present in the chart."
    )
    user_prompt = (
        "Draft an inpatient discharge summary and follow-up plan from this de-identified chart:\n"
        + json.dumps(deidentified, default=str)
    )

    llm_json, config, mode = request_structured_completion(system_prompt, user_prompt)
    fallback = _deterministic_discharge_fallback(deidentified)

    draft_summary = str((llm_json or {}).get("draft_summary") or fallback["draft_summary"])
    follow_up = str((llm_json or {}).get("follow_up_instructions") or fallback["follow_up_instructions"])
    raw_meds = (llm_json or {}).get("medication_reconciliation")
    med_reconciliation = (
        [str(item) for item in raw_meds]
        if isinstance(raw_meds, list)
        else fallback["medication_reconciliation"]
    )

    metadata = _build_metadata(config, mode)
    create_audit_log(
        db=db,
        user_id=actor_user_id,
        action="AI_DISCHARGE_DRAFT",
        entity_type="ADMISSION",
        entity_id=admission_id,
        details=f"Generated discharge summary draft via {metadata.provider} ({metadata.mode})",
    )
    db.commit()

    return DischargeDraftResponse(
        admission_id=admission_id,
        admission_number=handover["admission_number"],
        draft_summary=draft_summary,
        follow_up_instructions=follow_up,
        medication_reconciliation=med_reconciliation,
        metadata=metadata,
    )


def answer_chart_question(
    db: Session,
    admission_id: int,
    question: str,
    actor_user_id: int,
) -> ChartQAResponse:
    clean_question = question.strip()
    if not clean_question:
        raise ValueError("Question cannot be empty")

    handover = generate_handover_summary(db, admission_id)
    timeline = get_unified_clinical_timeline(db, admission_id)
    deidentified = build_deidentified_clinical_context(handover, timeline)

    system_prompt = (
        "You are a hospital clinical chart Q&A assistant. Answer the clinician's question using ONLY "
        "the provided de-identified inpatient record. Return ONLY valid JSON with key 'answer' (string). "
        "If data is missing from the record, state that clearly."
    )
    user_prompt = (
        f"Clinician question: {clean_question}\n\n"
        "De-identified inpatient record:\n"
        + json.dumps(deidentified, default=str)
    )

    llm_json, config, mode = request_structured_completion(system_prompt, user_prompt)
    answer = str((llm_json or {}).get("answer") or _deterministic_qa_fallback(deidentified, clean_question))

    cited_events = _select_relevant_citations(timeline, clean_question)
    citations = [
        ChartQACitation(
            event_type=ev["event_type"],
            timestamp=ev["timestamp"],
            title=ev["title"],
        )
        for ev in cited_events
    ]

    metadata = _build_metadata(config, mode)
    create_audit_log(
        db=db,
        user_id=actor_user_id,
        action="AI_CHART_QA",
        entity_type="ADMISSION",
        entity_id=admission_id,
        details=f"Answered clinical chart Q&A via {metadata.provider} ({metadata.mode})",
    )
    db.commit()

    return ChartQAResponse(
        admission_id=admission_id,
        admission_number=handover["admission_number"],
        question=clean_question,
        answer=answer,
        citations=citations,
        metadata=metadata,
    )


def get_ai_service_status() -> dict[str, Any]:
    config = get_llm_config()
    return {
        "service": "CareLinkAICoPilot",
        "configured_provider": config.provider,
        "model": config.model,
        "live_inference_enabled": config.live_enabled,
        "pii_redaction_enabled": True,
    }
