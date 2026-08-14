"""Calls Vexa's OWN existing meeting-audio transcription service (the same one bots' recordings
already go through — `vexa/deploy/transcription`, an OpenAI-Whisper-API-compatible service built
on faster-whisper, fronted by nginx) — used EXACTLY as it already exists, no changes to that
service. Mirrors meeting_client.py's own conventions in this same package (env-var URL, one
custom exception, a fresh httpx.AsyncClient per call).

Endpoint used: `POST /v1/audio/transcriptions` — synchronous (one call, no job id/polling/
webhook; confirmed by reading its source directly). It blocks until the full transcript is
ready, so the generous timeout below matters more than it would for a cheap listing call.
"""
import os

import httpx

TRANSCRIPTION_SERVICE_URL = os.environ.get("TRANSCRIPTION_SERVICE_URL", "http://127.0.0.1:8083")
# Shared secret — must equal the transcription worker's own API_TOKEN (see
# vexa/deploy/transcription/.env). Empty by default: the worker treats a missing token
# requirement as a no-op check, same "only send it if configured" pattern used nowhere else in
# THIS codebase yet, but consistent with how optional auth is guarded elsewhere in custom-backend.
TRANSCRIPTION_SERVICE_TOKEN = os.environ.get("TRANSCRIPTION_SERVICE_TOKEN", "")

# The nginx front door's own proxy_read_timeout (vexa/deploy/transcription/nginx.conf) is 300s —
# match it, since a real multi-minute recording can legitimately take that long to transcribe.
TRANSCRIBE_TIMEOUT_SECONDS = 300.0


class TranscriptionServiceUnavailable(Exception):
    pass


async def transcribe(path: str, filename: str) -> dict:
    """Uploads the audio file at `path` and returns the full transcript response: `{"text",
    "language", "language_probability", "duration", "segments": [...]}`. One retry on a 503
    (worker briefly out of capacity — its own admission-control response, not a real failure),
    honoring the `Retry-After` header it sends; any other non-200, or a second 503, raises."""
    url = f"{TRANSCRIPTION_SERVICE_URL.rstrip('/')}/v1/audio/transcriptions"
    headers = {"X-API-Key": TRANSCRIPTION_SERVICE_TOKEN} if TRANSCRIPTION_SERVICE_TOKEN else {}

    with open(path, "rb") as f:
        content = f.read()

    async def _post() -> httpx.Response:
        files = {"file": (filename, content)}
        # `model` is required by the endpoint's own schema but IGNORED server-side (the worker
        # always uses its own configured MODEL_SIZE) — any non-empty value satisfies it.
        data = {"model": "whisper-1", "response_format": "verbose_json"}
        async with httpx.AsyncClient(timeout=TRANSCRIBE_TIMEOUT_SECONDS) as client:
            return await client.post(url, files=files, data=data, headers=headers)

    try:
        r = await _post()
        if r.status_code == 503:
            retry_after = float(r.headers.get("Retry-After", "2"))
            import asyncio
            await asyncio.sleep(min(retry_after, 10.0))
            r = await _post()
    except Exception as e:  # noqa: BLE001
        raise TranscriptionServiceUnavailable(f"transcription service unreachable: {e}") from e

    if r.status_code != 200:
        raise TranscriptionServiceUnavailable(f"transcription service returned {r.status_code} for {url}: {r.text[:300]}")
    return r.json()
