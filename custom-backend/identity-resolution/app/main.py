"""identity-resolution — resolve a name mentioned in a question to a canonical
person_id, disambiguating when multiple people share a name.

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and
of every other custom-backend service — no shared imports, no shared process.
Scaffold stage: only a health check exists; see README.md for what's next.
"""
from fastapi import FastAPI

app = FastAPI(title="identity-resolution")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "identity-resolution"}
