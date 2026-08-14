"""Calls a local Ollama model to extract facts from document text. Mirrors
knowledge-base/app/ollama_client.py exactly (same env vars, same contract) — a separate copy
rather than a shared import because this service has no shared imports with any other
custom-backend service, per every README's own "standalone service" boundary."""
import os

import httpx

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")
_TIMEOUT_S = float(os.environ.get("OLLAMA_TIMEOUT_S", "180"))


class OllamaUnavailable(Exception):
    """Ollama did not respond (not running, wrong URL, or the model isn't pulled)."""


async def generate(prompt: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_S) as client:
            r = await client.post(
                f"{OLLAMA_URL.rstrip('/')}/api/generate",
                json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            )
    except Exception as e:  # noqa: BLE001
        raise OllamaUnavailable(
            f"could not reach Ollama at {OLLAMA_URL} (model={OLLAMA_MODEL}): {e}"
        ) from e
    if r.status_code != 200:
        raise OllamaUnavailable(f"Ollama returned {r.status_code}: {r.text[:500]}")
    return r.json().get("response", "")
