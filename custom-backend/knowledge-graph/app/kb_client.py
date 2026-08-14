"""Read-only calls into knowledge-base's EXISTING document registry — its public `GET /documents`
and the new `GET /documents/{id}/chunks` (added alongside this service specifically for this read;
see knowledge-base/app/main.py's docstring on that route). Never touches knowledge-base's upload
or processing code, mirroring notes_client.py's/meeting_client.py's own read-only relationship
with notes-generation/meeting-api.
"""
import os
from typing import List, Optional, TypedDict

import httpx

KNOWLEDGE_BASE_SERVICE_URL = os.environ.get("KNOWLEDGE_BASE_SERVICE_URL", "http://127.0.0.1:9107")


class KnowledgeBaseUnavailable(Exception):
    pass


class DocumentSummary(TypedDict):
    id: str
    filename: str
    file_type: str
    status: str


async def list_ready_documents() -> List[DocumentSummary]:
    """Every knowledge-base document with status="ready" — the only ones that have finished
    embedding and therefore have chunk text to extract facts from. A "processing"/"failed"
    document is skipped this poll and picked up on a later one once (if) it turns ready."""
    url = f"{KNOWLEDGE_BASE_SERVICE_URL.rstrip('/')}/documents"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url)
    except Exception as e:  # noqa: BLE001
        raise KnowledgeBaseUnavailable(f"knowledge-base unreachable: {e}") from e
    if r.status_code != 200:
        raise KnowledgeBaseUnavailable(f"knowledge-base returned {r.status_code} for {url}: {r.text[:300]}")
    docs = r.json() or []
    return [
        {"id": d["id"], "filename": d["filename"], "file_type": d["file_type"], "status": d["status"]}
        for d in docs if d.get("status") == "ready"
    ]


async def list_all_document_ids() -> set:
    """Every id currently in knowledge-base's `documents` table, regardless of status — the real,
    live "does this document still genuinely exist in Sources" set. Deliberately unfiltered
    (unlike list_ready_documents): a "processing" document is still real, not orphaned; only an
    id ABSENT from this set was actually deleted. Used by fact_extraction.prune_orphaned_facts to
    tell "deleted from Sources" apart from "still processing" — never treat the two the same."""
    url = f"{KNOWLEDGE_BASE_SERVICE_URL.rstrip('/')}/documents"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url)
    except Exception as e:  # noqa: BLE001
        raise KnowledgeBaseUnavailable(f"knowledge-base unreachable: {e}") from e
    if r.status_code != 200:
        raise KnowledgeBaseUnavailable(f"knowledge-base returned {r.status_code} for {url}: {r.text[:300]}")
    docs = r.json() or []
    return {d["id"] for d in docs}


async def fetch_document_text(document_id: str) -> Optional[str]:
    """The document's full indexed text, or None if it has none (shouldn't happen for a "ready"
    document, but a document with e.g. only whitespace chunks is possible)."""
    url = f"{KNOWLEDGE_BASE_SERVICE_URL.rstrip('/')}/documents/{document_id}/chunks"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url)
    except Exception as e:  # noqa: BLE001
        raise KnowledgeBaseUnavailable(f"knowledge-base unreachable: {e}") from e
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise KnowledgeBaseUnavailable(f"knowledge-base returned {r.status_code} for {url}: {r.text[:300]}")
    text = (r.json() or {}).get("text") or ""
    return text or None


async def fetch_filenames(document_ids: List[str]) -> dict:
    """{document_id: filename} for display purposes only (e.g. the review queue's "From
    <filename>") — best-effort: an unreachable knowledge-base leaves the dict empty rather than
    failing the caller (same "never crash on a downstream display join" pattern as
    extraction.py's meeting_title/meeting_date joins)."""
    if not document_ids:
        return {}
    try:
        docs = await list_ready_documents()
    except KnowledgeBaseUnavailable:
        return {}
    wanted = set(document_ids)
    return {d["id"]: d["filename"] for d in docs if d["id"] in wanted}
