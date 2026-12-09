"""
Provider-agnostic LLM inference client with offline deterministic fallback.

Supports:
- OpenAI-compatible Chat Completions endpoints (OpenAI, Ollama /v1, OpenRouter, etc.)
- Google Gemini generateContent REST API
- Automatic offline deterministic fallback when no API key is configured or on network error
"""

from dataclasses import dataclass
import json
import logging
import os
from typing import Any

import httpx2

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    provider: str
    model: str
    api_key: str | None
    base_url: str
    timeout_seconds: float
    live_enabled: bool


def get_llm_config() -> LLMConfig:
    """Reads AI provider settings dynamically from environment variables."""
    explicit_provider = (os.getenv("AI_PROVIDER") or "auto").strip().lower()
    timeout = float(os.getenv("AI_TIMEOUT_SECONDS", "20"))

    openai_key = os.getenv("AI_API_KEY") or os.getenv("OPENAI_API_KEY")
    gemini_key = os.getenv("GEMINI_API_KEY")

    if explicit_provider == "fallback":
        return LLMConfig(
            provider="carelink-deterministic",
            model="clinical-rules-v1",
            api_key=None,
            base_url="",
            timeout_seconds=timeout,
            live_enabled=False,
        )

    if explicit_provider == "gemini" or (explicit_provider == "auto" and gemini_key and not openai_key):
        model = os.getenv("AI_MODEL", "gemini-2.0-flash")
        base_url = os.getenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        key = os.getenv("AI_API_KEY") or gemini_key
        return LLMConfig(
            provider="gemini",
            model=model,
            api_key=key,
            base_url=base_url,
            timeout_seconds=timeout,
            live_enabled=bool(key),
        )

    if explicit_provider in ("openai", "ollama", "auto") and (openai_key or os.getenv("AI_BASE_URL")):
        model = os.getenv("AI_MODEL", "gpt-4o-mini")
        base_url = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        key = openai_key or ("ollama" if os.getenv("AI_BASE_URL") else None)
        return LLMConfig(
            provider="openai-compatible",
            model=model,
            api_key=key,
            base_url=base_url,
            timeout_seconds=timeout,
            live_enabled=bool(key),
        )

    return LLMConfig(
        provider="carelink-deterministic",
        model="clinical-rules-v1",
        api_key=None,
        base_url="",
        timeout_seconds=timeout,
        live_enabled=False,
    )


def _extract_json_block(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None


def _call_openai_compatible(
    config: LLMConfig,
    system_prompt: str,
    user_prompt: str,
) -> dict[str, Any] | None:
    url = f"{config.base_url}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config.api_key}",
    }
    payload = {
        "model": config.model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    response = httpx2.post(
        url,
        headers=headers,
        json=payload,
        timeout=config.timeout_seconds,
    )
    if response.status_code >= 400:
        logger.warning("OpenAI-compatible AI request failed with HTTP %s", response.status_code)
        return None

    data = response.json()
    content = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
    )
    return _extract_json_block(content)


def _call_gemini(
    config: LLMConfig,
    system_prompt: str,
    user_prompt: str,
) -> dict[str, Any] | None:
    url = f"{config.base_url}/models/{config.model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    response = httpx2.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": config.api_key or "",
        },
        json=payload,
        timeout=config.timeout_seconds,
    )
    if response.status_code >= 400:
        logger.warning("Gemini AI request failed with HTTP %s", response.status_code)
        return None

    data = response.json()
    parts = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [])
    )
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    return _extract_json_block(text)


def request_structured_completion(
    system_prompt: str,
    user_prompt: str,
) -> tuple[dict[str, Any] | None, LLMConfig, str]:
    """
    Attempts live structured JSON completion using configured provider.
    Returns (parsed_json_or_none, config, execution_mode).
    """
    config = get_llm_config()
    if not config.live_enabled:
        return None, config, "deterministic_fallback"

    try:
        if config.provider == "gemini":
            result = _call_gemini(config, system_prompt, user_prompt)
        else:
            result = _call_openai_compatible(config, system_prompt, user_prompt)
        if result is not None:
            return result, config, "live"
    except Exception as exc:
        logger.warning("Live AI inference failed, falling back to deterministic engine: %s", exc)

    return None, config, "deterministic_fallback"
