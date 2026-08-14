"""Calls a local Ollama model to turn a transcript into structured notes. Model name is
configurable (OLLAMA_MODEL, default llama3.1) — never hardcoded — so a deployment can swap
models without a code change."""
import json
import os
from typing import Any, Optional

import httpx

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")
_TIMEOUT_S = float(os.environ.get("OLLAMA_TIMEOUT_S", "180"))

PROMPT_TEMPLATE = """You are summarizing a meeting transcript. The transcript is speaker-labelled \
but may contain transcription errors — work with what's there.

Respond with ONLY a single JSON object, no other text, matching exactly this shape:
{{
  "summary": "a short paragraph (3-5 sentences) describing what was discussed",
  "decisions": ["each key decision made, as its own short string"],
  "action_items": [{{"item": "the action to take", "owner": "the responsible person's name, or null if not identifiable from the transcript"}}]
}}

If nothing decisive was discussed, "decisions" and "action_items" may be empty arrays — do not \
invent content that is not supported by the transcript.

TRANSCRIPT:
{transcript}
"""


class OllamaUnavailable(Exception):
    """Ollama did not respond (not running, wrong URL, or the model isn't pulled)."""


class OllamaParseError(Exception):
    """Ollama responded, but the response wasn't the JSON shape asked for."""

    def __init__(self, message: str, raw: str):
        self.raw = raw
        super().__init__(message)


def _extract_json(raw: str) -> dict:
    """Best-effort JSON extraction: try the whole string first, then the outermost {...} —
    models sometimes wrap JSON in prose or a code fence despite the instruction not to."""
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            pass
    raise OllamaParseError("model response was not valid JSON", raw)


def _normalize(parsed: dict) -> dict:
    summary = str(parsed.get("summary") or "").strip()
    decisions = [str(d).strip() for d in (parsed.get("decisions") or []) if str(d).strip()]
    action_items = []
    for raw_item in parsed.get("action_items") or []:
        if isinstance(raw_item, str):
            action_items.append({"item": raw_item.strip(), "owner": None})
        elif isinstance(raw_item, dict):
            item = str(raw_item.get("item") or "").strip()
            if not item:
                continue
            owner: Optional[str] = raw_item.get("owner")
            owner = str(owner).strip() if owner else None
            action_items.append({"item": item, "owner": owner or None})
    return {"summary": summary, "decisions": decisions, "action_items": action_items}


async def generate_notes(transcript_text: str) -> dict:
    """Returns {"summary", "decisions", "action_items", "raw", "model"}. Raises OllamaUnavailable
    (Ollama unreachable / model not pulled) or OllamaParseError (bad JSON — `raw` is preserved on
    the exception for storage/debugging, never silently discarded)."""
    if not transcript_text.strip():
        raise ValueError("transcript_text is empty — nothing to summarize")

    prompt = PROMPT_TEMPLATE.format(transcript=transcript_text)
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_S) as client:
            r = await client.post(
                f"{OLLAMA_URL.rstrip('/')}/api/generate",
                json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json"},
            )
    except Exception as e:  # noqa: BLE001
        raise OllamaUnavailable(
            f"could not reach Ollama at {OLLAMA_URL} (model={OLLAMA_MODEL}): {e}"
        ) from e
    if r.status_code != 200:
        raise OllamaUnavailable(f"Ollama returned {r.status_code}: {r.text[:500]}")

    body: dict[str, Any] = r.json()
    raw = body.get("response", "")
    parsed = _normalize(_extract_json(raw))
    return {**parsed, "raw": raw, "model": OLLAMA_MODEL}
