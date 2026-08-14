"""knowledge-base — pgvector + LlamaIndex based retrieval, for document upload, meeting-notes
ingestion, scope-resolved RAG chat, and document generation.

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and of every
other custom-backend service — no shared imports, no shared process.
"""
import asyncio
import hashlib
import os
import shutil
import uuid
from typing import List, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

import mammoth

from . import docgen, meeting_client, ollama_client, parsers, rag, scope, transcription_client, vector_store, video_extract
from .db import Base, SessionLocal, engine, get_db
from .models import ChatHistory, Document
from .schemas import (
    Candidates, ChatHistoryEntry, ChatHistoryPage, ChatIn, ChatOut, ConversationList,
    ConversationSummary, DocumentCandidate, DocumentOut, GeneratedDocumentOut, MeetingCandidate,
)

app = FastAPI(title="knowledge-base")

Base.metadata.create_all(bind=engine)


def _ensure_schema_patches() -> None:
    """Base.metadata.create_all only creates missing TABLES, never adds a missing COLUMN to a
    table that already exists — and this service has no migration tool (Alembic is explicitly
    deferred everywhere in custom-backend). `documents.source` was added after real deployments
    already had a populated `documents` table, so patch it in directly, once, at startup.
    Postgres only — a fresh sqlite test DB gets the column for free from the model via
    create_all, and sqlite's ADD COLUMN doesn't support IF NOT EXISTS anyway."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS source VARCHAR NOT NULL DEFAULT 'uploaded'"))
        conn.execute(text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_hash VARCHAR"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_content_hash ON documents (content_hash)"))


def _backfill_content_hashes() -> None:
    """`content_hash` is a new column — every row uploaded before this feature existed has none.
    Backfilled once at startup by hashing whatever's still on disk for each such row; a row whose
    file predates the storage fix (already deleted by the old always-cleanup behavior) has
    nothing to hash and is left at content_hash=None — correct, not a gap: it already can't be
    opened/previewed either, and NULL never matches another row's real hash in the duplicate
    check, so it simply never participates in dedup."""
    db = SessionLocal()
    try:
        rows = db.query(Document).filter(Document.content_hash.is_(None)).all()
        changed = False
        for row in rows:
            path = os.path.join(UPLOAD_DIR, f"{row.id}.{row.file_type}")
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    row.content_hash = hashlib.sha256(f.read()).hexdigest()
                changed = True
        if changed:
            db.commit()
    finally:
        db.close()


_ensure_schema_patches()

ALLOWED_EXTENSIONS = {"pdf", "docx", "pptx", "xlsx", "txt"}
# What Sources' "Upload Audio" advertises/accepts. The transcription worker itself has no format
# allow-list at all — it decodes with soundfile first, then falls back to ffmpeg (confirmed by
# reading vexa/core/meetings/services/transcription's own source), so in practice it would also
# accept webm/ogg/flac — but these three are the ones actually asked for and tested.
ALLOWED_AUDIO_EXTENSIONS = {"mp3", "wav", "m4a"}
AUDIO_MIME_TYPES = {"mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4"}
# mp4/mov are what Sources' "Upload Video" advertises/accepts (COR-21). Both containers extract
# cleanly via ffmpeg regardless of internal codec, so upload-side support isn't the limiting
# factor — mov's limiting factor is playback (see VIDEO_MIME_TYPES below), not extraction.
ALLOWED_VIDEO_EXTENSIONS = {"mp4", "mov"}
VIDEO_MIME_TYPES = {"mp4": "video/mp4", "mov": "video/quicktime"}
UPLOAD_DIR = os.environ.get("KB_UPLOAD_DIR", os.path.join(os.path.dirname(__file__), "..", "uploads"))
os.makedirs(UPLOAD_DIR, exist_ok=True)

_backfill_content_hashes()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "knowledge-base"}


def _process_document(doc_id: str, path: str, file_type: str, filename: str, upload_date_iso: str) -> None:
    """Runs in the background: parse -> chunk -> embed -> store, then flips status. A fresh
    session per background task — the request's own session is already closed by the time
    this runs.

    The file at `path` (UPLOAD_DIR) is deliberately left on disk, success or failure — it is
    this service's own permanent, independent copy of the original upload (see `upload_document`/
    `_save_generated_document_as_source`, which write it there before this function ever runs),
    NOT a staging file to clean up. `GET /documents/{doc_id}/file` serves it later for Sources'
    click-to-open. An earlier version of this function deleted it here once indexing finished,
    which meant nothing survived to ever reopen a document — confirmed live: UPLOAD_DIR was
    completely empty despite 10 "ready" documents in the table."""
    db = SessionLocal()
    try:
        row = db.get(Document, doc_id)
        try:
            sections = parsers.parse_file(path, file_type)
            li_docs = vector_store.build_chunks_source(
                sections, source_type="document", document_id=doc_id, filename=filename,
                file_type=file_type, date=upload_date_iso,
            )
            chunk_count = vector_store.index_documents(li_docs)
            row.status = "ready"
            row.chunk_count = chunk_count
        except Exception as e:  # noqa: BLE001 — status flips to failed, never crashes the worker
            row.status = "failed"
            row.error_message = str(e)[:2000]
        db.commit()
    finally:
        db.close()


def _process_audio(doc_id: str, path: str, file_type: str, filename: str, upload_date_iso: str) -> None:
    """Runs in the background, mirroring `_process_document`'s exact shape (fresh session, same
    status/error_message flip, same "leave the file on disk" rule from the storage fix) — but
    transcribe -> chunk -> embed instead of parse -> chunk -> embed. Deliberately a plain (sync)
    function, not `async def`, for the SAME reason `_process_document` is: Starlette runs a sync
    background task in a threadpool, off the main event loop, so the blocking embedding call
    below (`vector_store.index_documents`, already sync/blocking for ordinary documents too)
    never stalls the request-handling loop. `asyncio.run()` is safe to call here specifically
    BECAUSE this function executes in its own worker thread (its own fresh event loop), not the
    app's main one — calling it from an `async def` background task would raise ("asyncio.run()
    cannot be called from a running event loop"), which is why this stays sync."""
    db = SessionLocal()
    try:
        row = db.get(Document, doc_id)
        try:
            result = asyncio.run(transcription_client.transcribe(path, filename))
            text = (result.get("text") or "").strip()
            if not text:
                raise parsers.NoExtractableText("transcription produced no text (silence or unrecognized speech)")
            sections = [("transcript", text)]
            li_docs = vector_store.build_chunks_source(
                sections, source_type="audio", document_id=doc_id, filename=filename,
                file_type=file_type, date=upload_date_iso,
            )
            chunk_count = vector_store.index_documents(li_docs)
            row.status = "ready"
            row.chunk_count = chunk_count
        except Exception as e:  # noqa: BLE001 — status flips to failed, never crashes the worker
            row.status = "failed"
            row.error_message = str(e)[:2000]
        db.commit()
    finally:
        db.close()


def _process_video(doc_id: str, path: str, file_type: str, filename: str, upload_date_iso: str) -> None:
    """`_process_audio`'s exact twin (COR-21) — same fresh session, same status/error_message
    flip, same "leave the file on disk" storage-fix rule — with ONE step prepended: extract the
    audio track to a temp WAV via `video_extract.extract_audio_track` before handing off to the
    SAME `transcription_client.transcribe` call audio uploads already use. `source_type="video"`
    is the only thing that distinguishes a video's indexed chunks from an audio upload's — the
    rest of the pipeline (chunk via LlamaIndex, embed via Ollama, store in pgvector) doesn't
    know or care which kind of Source produced the transcript text.

    The video file at `path` (UPLOAD_DIR) is kept permanently, success or failure — same rule as
    every other Source type. The extracted WAV is a transient intermediate, NOT a Source of its
    own: it lives in the OS temp dir, never in UPLOAD_DIR, and is always removed in `finally`
    (success or failure) since only the raw video needs to survive for Sources' click-to-open."""
    db = SessionLocal()
    try:
        row = db.get(Document, doc_id)
        try:
            wav_path = video_extract.extract_audio_track(path)
            try:
                result = asyncio.run(transcription_client.transcribe(wav_path, filename))
            finally:
                try:
                    os.remove(wav_path)
                except OSError:
                    pass
            text = (result.get("text") or "").strip()
            if not text:
                raise parsers.NoExtractableText("transcription produced no text (silence or unrecognized speech)")
            sections = [("transcript", text)]
            li_docs = vector_store.build_chunks_source(
                sections, source_type="video", document_id=doc_id, filename=filename,
                file_type=file_type, date=upload_date_iso,
            )
            chunk_count = vector_store.index_documents(li_docs)
            row.status = "ready"
            row.chunk_count = chunk_count
        except Exception as e:  # noqa: BLE001 — status flips to failed, never crashes the worker
            row.status = "failed"
            row.error_message = str(e)[:2000]
        db.commit()
    finally:
        db.close()


def _save_generated_document_as_source(background_tasks: BackgroundTasks, db: Session, *, filename: str, fmt: str) -> None:
    """Copies a just-generated file (already written to docgen.GEN_DIR — that copy is what the
    chat response's download link serves, and is left untouched here) into UPLOAD_DIR under a
    fresh doc_id and creates a `documents` row for it, exactly like a manual upload — then queues
    the SAME background processing (_process_document): parse -> chunk -> embed -> pgvector, so
    it's retrievable in Chat like any other Source. `source="generated_chat"` is the only
    difference from a real upload's row; `_process_document` itself doesn't know or care which
    kind of Document it was given, and deletes its OWN UPLOAD_DIR copy once processing finishes,
    same as it always does for an upload's staging file — the GEN_DIR original survives that."""
    src_path = os.path.join(docgen.GEN_DIR, filename)
    doc_id = uuid.uuid4().hex
    dest_path = os.path.join(UPLOAD_DIR, f"{doc_id}.{fmt}")
    shutil.copyfile(src_path, dest_path)
    with open(dest_path, "rb") as f:
        content_hash = hashlib.sha256(f.read()).hexdigest()

    row = Document(id=doc_id, filename=filename, file_type=fmt, status="processing", source="generated_chat", content_hash=content_hash)
    db.add(row)
    db.commit()
    db.refresh(row)

    background_tasks.add_task(_process_document, doc_id, dest_path, fmt, filename, row.upload_date.isoformat())


def _check_duplicate_or_replace(db: Session, *, content_hash: str, replace_id: Optional[str]) -> Optional[JSONResponse]:
    """Shared by upload_document and upload_audio so the two endpoints can't drift.

    If `replace_id` is given, the caller has ALREADY shown the user a duplicate prompt and they
    explicitly chose "replace" — delete that document now (file + vector chunks + row, the same
    three things DELETE /documents/{id} removes) and return None so the caller proceeds with a
    normal save. No duplicate re-check in this branch: the user already confirmed intent.

    Otherwise, looks up `content_hash` (the new upload's own SHA-256) against every existing
    document's hash. A match means genuinely identical file BYTES, never just a matching
    filename — returns a 409 with the existing row's info so the caller can show the user a
    replace/keep-existing choice instead of silently re-processing (and re-embedding, and
    re-extracting facts from) content already in Sources. Returns None (safe to proceed) if
    nothing matches."""
    if replace_id:
        old = db.get(Document, replace_id)
        if old is not None:
            vector_store.delete_document_chunks(replace_id)
            old_path = os.path.join(UPLOAD_DIR, f"{replace_id}.{old.file_type}")
            db.delete(old)
            db.commit()
            try:
                os.remove(old_path)
            except OSError:
                pass
        return None

    existing = db.query(Document).filter(Document.content_hash == content_hash).first()
    if existing is not None:
        return JSONResponse(status_code=409, content={
            "duplicate": True,
            "existing_document": jsonable_encoder(DocumentOut.model_validate(existing)),
        })
    return None


@app.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    replace_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(422, detail=f"unsupported file type '.{ext}' — allowed: {sorted(ALLOWED_EXTENSIONS)}")

    content = await file.read()
    content_hash = hashlib.sha256(content).hexdigest()
    duplicate_response = _check_duplicate_or_replace(db, content_hash=content_hash, replace_id=replace_id)
    if duplicate_response is not None:
        return duplicate_response

    doc_id = uuid.uuid4().hex
    dest_path = os.path.join(UPLOAD_DIR, f"{doc_id}.{ext}")
    with open(dest_path, "wb") as out:
        out.write(content)

    row = Document(id=doc_id, filename=name, file_type=ext, status="processing", content_hash=content_hash)
    db.add(row)
    db.commit()
    db.refresh(row)

    background_tasks.add_task(_process_document, doc_id, dest_path, ext, name, row.upload_date.isoformat())
    return row


@app.post("/audio", response_model=DocumentOut, status_code=201)
async def upload_audio(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    replace_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Audio counterpart to `upload_document` — same shape (save to UPLOAD_DIR, create a
    `documents` row, queue background processing, return 201 immediately with status
    "processing"), reusing the SAME `documents` table and Sources list, per the brief: audio is
    a Source like any other, not a separate feature with its own list. `file_type` stores the
    real extension (mp3/wav/m4a), matching every other Document row's convention, so the on-disk
    filename/media-type stay correct — `source_type="audio"` (set in `_process_audio`, on the
    embedded chunks' own metadata) is the tag that actually distinguishes it for retrieval/
    citations, not this column. Same duplicate-detection/replace logic as upload_document,
    via the shared `_check_duplicate_or_replace` — one hash column, one dedup rule, for every
    Source type."""
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(422, detail=f"unsupported audio type '.{ext}' — allowed: {sorted(ALLOWED_AUDIO_EXTENSIONS)}")

    content = await file.read()
    content_hash = hashlib.sha256(content).hexdigest()
    duplicate_response = _check_duplicate_or_replace(db, content_hash=content_hash, replace_id=replace_id)
    if duplicate_response is not None:
        return duplicate_response

    doc_id = uuid.uuid4().hex
    dest_path = os.path.join(UPLOAD_DIR, f"{doc_id}.{ext}")
    with open(dest_path, "wb") as out:
        out.write(content)

    row = Document(id=doc_id, filename=name, file_type=ext, status="processing", content_hash=content_hash)
    db.add(row)
    db.commit()
    db.refresh(row)

    background_tasks.add_task(_process_audio, doc_id, dest_path, ext, name, row.upload_date.isoformat())
    return row


@app.post("/video", response_model=DocumentOut, status_code=201)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    replace_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Video counterpart to `upload_audio` (COR-21) — identical shape (save the RAW video to
    UPLOAD_DIR, create a `documents` row, queue background processing, return 201 immediately
    with status "processing"), reusing the same `documents` table and Sources list. `file_type`
    stores the real extension (mp4/mov), matching every other Document row's convention, so
    `preview_document`'s path reconstruction and MIME lookup keep working unchanged.
    `_process_video` is where the one genuinely new step lives (extract audio via ffmpeg before
    transcribing) — this endpoint itself does nothing video-specific beyond the extension
    allow-list. Same duplicate-detection/replace logic as upload_document/upload_audio, via the
    shared `_check_duplicate_or_replace` — one hash column, one dedup rule, for every Source
    type."""
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(422, detail=f"unsupported video type '.{ext}' — allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}")

    content = await file.read()
    content_hash = hashlib.sha256(content).hexdigest()
    duplicate_response = _check_duplicate_or_replace(db, content_hash=content_hash, replace_id=replace_id)
    if duplicate_response is not None:
        return duplicate_response

    doc_id = uuid.uuid4().hex
    dest_path = os.path.join(UPLOAD_DIR, f"{doc_id}.{ext}")
    with open(dest_path, "wb") as out:
        out.write(content)

    row = Document(id=doc_id, filename=name, file_type=ext, status="processing", content_hash=content_hash)
    db.add(row)
    db.commit()
    db.refresh(row)

    background_tasks.add_task(_process_video, doc_id, dest_path, ext, name, row.upload_date.isoformat())
    return row


@app.get("/documents", response_model=List[DocumentOut])
def list_documents(db: Session = Depends(get_db)):
    return db.query(Document).order_by(Document.upload_date.desc()).all()


@app.get("/documents/{doc_id}/chunks")
def document_chunks(doc_id: str, db: Session = Depends(get_db)):
    """Read-only: every indexed chunk's text for one document, concatenated. Added for
    knowledge-graph's fact-extraction poll — the raw uploaded file is gone by the time processing
    finishes (see `_process_document` above), so this is the only remaining source of a
    document's full text. Does not touch upload/processing at all, same "new read endpoint over
    already-produced data" pattern as every other cross-service read in custom-backend (e.g.
    notes-generation's own `GET /notes/{id}`)."""
    row = db.get(Document, doc_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"no document with id '{doc_id}'")
    return {"document_id": doc_id, "text": vector_store.document_chunks_text(doc_id) or ""}


# A minimal, readable stylesheet for mammoth's converted DOCX HTML — mammoth emits bare
# semantic tags (h1/h2/p/ul/strong/...) with no styling of its own, so an unstyled page would be
# left-aligned tiny black-on-white text with no breathing room. Light theme deliberately, not
# dark — this renders inside a plain <iframe>, independent of the host app's own theme, and a
# document preview reads most naturally on a white "page".
DOCX_PREVIEW_HEAD = """<meta charset="utf-8">
<style>
  body { font-family: -apple-system, "Segoe UI", Arial, sans-serif; max-width: 760px; margin: 32px auto;
         padding: 0 24px 60px; color: #1a1a1a; line-height: 1.6; font-size: 15px; }
  h1, h2, h3 { line-height: 1.3; }
  table { border-collapse: collapse; }
  td, th { border: 1px solid #ccc; padding: 6px 10px; }
</style>"""


@app.get("/documents/{doc_id}/preview")
def preview_document(doc_id: str, db: Session = Depends(get_db)):
    """Serves a document for browser-native viewing — always `Content-Disposition: inline`,
    never "attachment", so the browser renders it instead of prompting a Save-As download.
    Opened via a plain `<a target="_blank">` in documents.tsx's DocumentRow: a genuine new
    BROWSER tab, not an in-app viewer (an earlier <iframe>-based in-app tab was removed per
    correction). The old `GET /documents/{doc_id}/file` (attachment-disposition download) is
    retired, not kept alongside it — nothing else in this app used it.

    PDF/TXT/audio (mp3/wav/m4a): browsers render/play these natively inline, so the raw file is
    served as-is (from the same UPLOAD_DIR permanent copy the storage fix put there — see
    `_process_document`'s docstring), with an explicit `media_type` for audio (AUDIO_MIME_TYPES)
    since relying on the OS's own mimetype guess for e.g. `.m4a` isn't reliable enough to trust
    for "will the browser actually play this inline" — trustworthy here specifically because
    `upload_audio` only ever writes the three extensions in ALLOWED_AUDIO_EXTENSIONS to disk.
    DOCX: no browser renders that format natively, so it's converted to clean HTML via mammoth
    (verified against a real generated .docx — headings/lists/bold survive, zero warnings)
    rather than shown as a raw-bytes download or a lossy plain-text dump. PPTX/XLSX (also
    technically uploadable, but out of this scope) fall through to the raw-file branch — an
    inline-disposition file the browser doesn't know how to render inline may still prompt a
    download; that's a real limitation, not something silently pretended to be solved.

    404s cleanly for a document whose row is gone, or whose on-disk copy predates the storage fix
    (already deleted by the old always-cleanup behavior) — must be re-uploaded; there is nothing
    left to recover."""
    row = db.get(Document, doc_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"no document with id '{doc_id}'")
    path = os.path.join(UPLOAD_DIR, f"{doc_id}.{row.file_type}")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="no stored file for this document (uploaded before the storage fix — re-upload it)")

    if row.file_type == "docx":
        with open(path, "rb") as f:
            converted = mammoth.convert_to_html(f)
        html = f"<!doctype html><html><head>{DOCX_PREVIEW_HEAD}</head><body>{converted.value}</body></html>"
        return Response(content=html, media_type="text/html")

    if row.file_type in AUDIO_MIME_TYPES:
        return FileResponse(path, filename=row.filename, media_type=AUDIO_MIME_TYPES[row.file_type], content_disposition_type="inline")

    if row.file_type in VIDEO_MIME_TYPES:
        # Same reasoning as the audio branch: don't trust the OS's own mimetype guess for e.g.
        # .mov, an explicit media_type is what makes the browser actually render it inline
        # instead of falling back to a download prompt (COR-21).
        return FileResponse(path, filename=row.filename, media_type=VIDEO_MIME_TYPES[row.file_type], content_disposition_type="inline")

    return FileResponse(path, filename=row.filename, content_disposition_type="inline")


@app.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    """Removes a Source — its row here AND its chunks from the vector store, so it stops showing
    up in the list AND stops being retrievable in Chat, for both an uploaded file and one
    generated_chat saved automatically. Does not touch the downloadable original in
    docgen.GEN_DIR (a generated document's chat-response download link keeps working even after
    its Sources-list copy is deleted) — the brief asks for it to "remove it from the list and
    from retrieval," not to revoke the original download."""
    row = db.get(Document, doc_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"no document with id '{doc_id}'")
    vector_store.delete_document_chunks(doc_id)
    db.delete(row)
    db.commit()
    return Response(status_code=204)


def _sections_from_notes(notes: dict) -> list:
    sections = []
    summary = (notes.get("summary") or "").strip()
    if summary:
        sections.append(("summary", summary))
    decisions = notes.get("decisions") or []
    if decisions:
        sections.append(("decisions", "\n".join(f"- {d}" for d in decisions)))
    action_items = notes.get("action_items") or []
    if action_items:
        lines = []
        for ai in action_items:
            item = (ai.get("item") or "").strip()
            if not item:
                continue
            owner = ai.get("owner")
            lines.append(f"- {item}" + (f" (owner: {owner})" if owner else ""))
        if lines:
            sections.append(("action items", "\n".join(lines)))
    return sections


@app.post("/sync/meetings")
async def sync_meetings():
    """Pulls every completed meeting from meeting-api and, for each one notes-generation has
    already produced notes for, indexes its summary/decisions/action-items alongside uploaded
    documents in the same vector store (source_type="meeting"). Idempotent — a meeting already
    indexed is skipped, not re-embedded. Only meetings with at least one non-empty section are
    indexed (#kb-2: no forced placeholder rows for a meeting with nothing decided/assigned)."""
    already = {m["id"] for m in vector_store.known_meetings()}
    meetings = await meeting_client.list_completed_meetings()

    synced, no_notes_yet, empty = [], [], []
    for m in meetings:
        native_id = m["native_meeting_id"]
        if native_id in already:
            continue
        notes = await meeting_client.fetch_notes(native_id)
        if notes is None:
            no_notes_yet.append(native_id)
            continue
        sections = _sections_from_notes(notes)
        if not sections:
            empty.append(native_id)
            continue
        li_docs = vector_store.build_chunks_source(
            sections, source_type="meeting", meeting_id=native_id, title=m["title"],
            platform=m["platform"], date=m["start_time"] or notes.get("generated_at"),
        )
        chunk_count = vector_store.index_documents(li_docs)
        synced.append({"meeting_id": native_id, "title": m["title"], "chunks": chunk_count})

    return {"synced": synced, "already_indexed": sorted(already),
            "skipped_no_notes_yet": no_notes_yet, "skipped_empty_notes": empty}


def _known_by_id(ids: Optional[list], known: dict) -> list:
    return [known[i] for i in (ids or []) if i in known]


def _candidates_field(meetings: list, documents: list) -> Optional[Candidates]:
    if not meetings and not documents:
        return None
    return Candidates(
        meetings=[MeetingCandidate(id=m["id"], title=m["title"], date=m.get("date")) for m in meetings],
        documents=[DocumentCandidate(id=d["id"], filename=d["filename"], date=d.get("date")) for d in documents],
    )


def _confirmation_prefix(meetings: list, documents: list) -> str:
    """"Got it — looking at X. " — prepended to the answer whenever a scope is newly selected or
    switched (a checkbox pick, an "Other" pick, or an automatic mid-conversation switch), per the
    brief: the user must see an explicit acknowledgement, never a silent jump into the answer."""
    names = [f'"{m["title"]}"' for m in meetings if m.get("title")] + \
            [f'"{d["filename"]}"' for d in documents if d.get("filename")]
    if not names:
        return ""
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"Got it — looking at {joined}. "


def _sticky_scope(db: Session, *, user_id: str, conversation_id: str) -> Optional[dict]:
    """The scope actually used on this thread's most recent FINAL response — {"meetings": [...],
    "documents": [...]} (both empty = global) — or None if this thread has no prior message to
    stick to yet. Read-only reuse of `resolved_scope`, which `_save_history` already wrote for
    display/audit but nothing read back until now."""
    row = (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == user_id, ChatHistory.conversation_id == conversation_id)
        .order_by(ChatHistory.created_at.desc())
        .first()
    )
    if row is None:
        return None
    return row.resolved_scope or {"meetings": [], "documents": []}


def _scope_ids(scope_dict: dict) -> set:
    return {m["id"] for m in scope_dict.get("meetings", [])} | {d["id"] for d in scope_dict.get("documents", [])}


def _resolve_with_sticky_scope(db: Session, *, user_id: str, conversation_id: str, question: str) -> dict:
    """Sticky scope, with smart switching: once a thread has settled on a meeting/document (or
    explicitly "global"), a plain follow-up stays on it — re-running scope.resolve_scope from
    scratch on every message would treat pronoun-laden follow-ups ("what about the budget?") as
    unscoped and re-open the whole global/ambiguous search. Only a message that ITSELF clearly
    resolves to a *different* specific meeting/document (the same date/name matching
    scope.resolve_scope always used) overrides the sticky scope — flagged with "announce" so the
    caller confirms the switch, per the brief. A clear-but-ambiguous new reference always
    re-triggers disambiguation, regardless of the current sticky scope."""
    sticky = _sticky_scope(db, user_id=user_id, conversation_id=conversation_id)
    new_ref = scope.resolve_scope(question)

    if new_ref["kind"] == "ambiguous":
        return new_ref

    if new_ref["kind"] == "resolved":
        new_ids = set(new_ref["meeting_ids"]) | set(new_ref["document_ids"])
        if sticky is not None and _scope_ids(sticky) == new_ids:
            return new_ref  # same scope re-referenced — no switch, no announcement
        return {**new_ref, "announce": True}

    # new_ref["kind"] == "global": this message itself references nothing specific.
    if sticky and (sticky.get("meetings") or sticky.get("documents")):
        return {
            "kind": "resolved",
            "meeting_ids": [m["id"] for m in sticky["meetings"]],
            "document_ids": [d["id"] for d in sticky["documents"]],
            "meetings": sticky["meetings"],
            "documents": sticky["documents"],
        }
    return new_ref  # nothing to stick to (first message, or sticky was already global) — global


GREETING_PROMPT = 'Reply with ONE brief, friendly sentence greeting the user back. They said: "{message}"'


def _save_history(db: Session, *, user_id: str, conversation_id: str, question: str, resp: ChatOut) -> None:
    """Persists a FINAL /chat response only — an "ambiguous" (candidates-only) response is an
    intermediate disambiguation step and is never written here; the caller simply doesn't call
    this for that branch. `user_id` is trusted from the caller's x-user-id header (see
    ChatHistory's own docstring for why). Sets `resp.history_id` in place so the UI can offer a
    delete action on THIS session's message immediately, not only after GET /chat/history
    surfaces it on a later reload."""
    row = ChatHistory(
        user_id=user_id, conversation_id=conversation_id, question=question, answer=resp.answer,
        citations=[c.model_dump() for c in resp.citations],
        resolved_scope=resp.resolved.model_dump() if resp.resolved else None,
        status="refused" if resp.answer == rag.NOTHING_FOUND else "answered",
    )
    db.add(row)
    db.commit()
    resp.history_id = row.id


@app.post("/chat", response_model=ChatOut)
async def chat(body: ChatIn, background_tasks: BackgroundTasks, x_user_id: str = Header(default="anonymous"), db: Session = Depends(get_db)):
    question = body.question.strip()
    if not question:
        raise HTTPException(422, detail="'question' must not be empty")

    # The thread this belongs to — continue what the caller sent, or mint a fresh one (a
    # "+ New Chat" click omits conversation_id on the client's next message). Resolved ONCE,
    # up front, so every branch below (including "ambiguous", which persists nothing but must
    # still echo it back) reports the SAME id.
    conversation_id = body.conversation_id or uuid.uuid4().hex

    # Plain small talk short-circuits everything below — no retrieval, no scope resolution,
    # and explicitly NOT the "couldn't find anything" refusal (greetings aren't a database
    # question at all).
    if scope.is_greeting(question):
        reply = await ollama_client.generate(GREETING_PROMPT.format(message=question))
        resp = ChatOut(status="answered", conversation_id=conversation_id, answer=reply.strip() or "Hi there!")
        _save_history(db, user_id=x_user_id, conversation_id=conversation_id, question=question, resp=resp)
        return resp

    known_meetings = {m["id"]: m for m in vector_store.known_meetings()}
    known_documents = {d["id"]: d for d in vector_store.known_documents()}

    meeting_ids, document_ids = body.meeting_ids, body.document_ids
    resolved_meetings, resolved_documents = [], []
    answer_prefix = ""

    if meeting_ids or document_ids:
        # Explicit scope — the user just picked checkbox(es) off a disambiguation prompt. Always
        # confirm: this IS the "newly selected scope" moment, never a silent continuation.
        resolved_meetings = _known_by_id(meeting_ids, known_meetings)
        resolved_documents = _known_by_id(document_ids, known_documents)
        if resolved_meetings or resolved_documents:
            answer_prefix = _confirmation_prefix(resolved_meetings, resolved_documents)
    elif body.disambiguation_text and (body.candidate_meeting_ids or body.candidate_document_ids):
        cand_meetings = _known_by_id(body.candidate_meeting_ids, known_meetings)
        cand_documents = _known_by_id(body.candidate_document_ids, known_documents)
        picked = scope.resolve_disambiguation(
            body.disambiguation_text, candidate_meetings=cand_meetings, candidate_documents=cand_documents,
            all_meetings=list(known_meetings.values()), all_documents=list(known_documents.values()),
        )
        if picked["kind"] == "none":
            # The "Other — please specify" text matched nothing — not among the narrowed
            # candidates, not anywhere else in the known corpus either. Say so plainly and let the
            # user retry or use the checkboxes; never guess a scope from thin air.
            return ChatOut(status="not_found", conversation_id=conversation_id, answer=None)
        if picked["kind"] == "ambiguous":
            return ChatOut(
                status="ambiguous", conversation_id=conversation_id, answer=None,
                candidates=_candidates_field(picked["meetings"], picked["documents"]),
            )
        resolved_meetings, resolved_documents = picked["meetings"], picked["documents"]
        meeting_ids = [m["id"] for m in resolved_meetings]
        document_ids = [d["id"] for d in resolved_documents]
        answer_prefix = _confirmation_prefix(resolved_meetings, resolved_documents)
    else:
        result = _resolve_with_sticky_scope(db, user_id=x_user_id, conversation_id=conversation_id, question=question)
        if result["kind"] == "ambiguous":
            return ChatOut(
                status="ambiguous",
                conversation_id=conversation_id,
                answer=None,
                candidates=_candidates_field(result["meetings"], result["documents"]),
            )
        if result["kind"] == "resolved":
            meeting_ids, document_ids = result["meeting_ids"], result["document_ids"]
            resolved_meetings, resolved_documents = result["meetings"], result["documents"]
            if result.get("announce"):
                answer_prefix = _confirmation_prefix(resolved_meetings, resolved_documents)
        # else "global" — meeting_ids/document_ids stay None, search everything.

    resolved_field = _candidates_field(resolved_meetings, resolved_documents)

    if await docgen.detect_generation_intent(question):
        fmt = docgen.detect_format(question)
        markdown, citations, ambiguous_sources = await docgen.draft_markdown(
            question, meeting_ids=meeting_ids, document_ids=document_ids,
        )
        if ambiguous_sources is not None:
            # Same shape/reasoning as the plain-answer path's own ambiguous case just below —
            # refuse to draft from more than one unrelated source silently; ask first.
            return ChatOut(
                status="ambiguous", conversation_id=conversation_id, answer=None,
                candidates=_candidates_field(ambiguous_sources["meetings"], ambiguous_sources["documents"]),
            )
        if markdown == rag.NOTHING_FOUND:
            resp = ChatOut(status="answered", conversation_id=conversation_id, answer=answer_prefix + markdown, citations=[], resolved=resolved_field)
            _save_history(db, user_id=x_user_id, conversation_id=conversation_id, question=question, resp=resp)
            return resp
        title = await docgen.generate_title(markdown)
        filename = docgen.generate_file(markdown, fmt, filename_base=title)
        _save_generated_document_as_source(background_tasks, db, filename=filename, fmt=fmt)
        resp = ChatOut(
            status="answered", conversation_id=conversation_id,
            answer=answer_prefix + f"I've drafted that as a .{fmt} file — download it below. It's also been added to your Sources list.",
            citations=citations, resolved=resolved_field,
            generated_document=GeneratedDocumentOut(filename=filename, download_url=f"/files/{filename}", format=fmt),
        )
        _save_history(db, user_id=x_user_id, conversation_id=conversation_id, question=question, resp=resp)
        return resp

    answer, citations, ambiguous_sources = await rag.answer_question(
        question, meeting_ids=meeting_ids, document_ids=document_ids,
    )
    if ambiguous_sources is not None:
        # Relevant chunks span multiple distinct meetings/documents with no explicit scope to
        # pick one — same "ambiguous" shape as scope.resolve_scope's pre-retrieval check, so the
        # existing checkbox UI renders it. NEVER persisted (an intermediate step, same rule as
        # scope.resolve_scope's own ambiguous case) and NEVER calls Ollama, so no summary content
        # can leak into the prompt shown before the user picks one.
        return ChatOut(
            status="ambiguous", conversation_id=conversation_id, answer=None,
            candidates=_candidates_field(ambiguous_sources["meetings"], ambiguous_sources["documents"]),
        )
    answer = answer_prefix + answer
    resp = ChatOut(status="answered", conversation_id=conversation_id, answer=answer, citations=citations, resolved=resolved_field)
    _save_history(db, user_id=x_user_id, conversation_id=conversation_id, question=question, resp=resp)
    return resp


@app.get("/chat/history", response_model=ChatHistoryPage)
def get_chat_history(
    x_user_id: str = Header(default="anonymous"),
    limit: int = Query(default=50, ge=1, le=200),
    before: Optional[str] = Query(default=None, description="id of the oldest entry already loaded — returns entries older than it"),
    db: Session = Depends(get_db),
):
    """Newest first, owner-scoped to the caller's x-user-id. Cursor-paginated (`before=<id>`)
    rather than offset-based — an offset page can skip or duplicate rows if new entries land
    between page loads; a cursor on `created_at` can't."""
    q = db.query(ChatHistory).filter(ChatHistory.user_id == x_user_id)
    if before:
        cursor = db.get(ChatHistory, before)
        if cursor is not None and cursor.user_id == x_user_id:
            q = q.filter(ChatHistory.created_at < cursor.created_at)
    rows = q.order_by(ChatHistory.created_at.desc()).limit(limit + 1).all()
    has_more = len(rows) > limit
    return ChatHistoryPage(entries=[ChatHistoryEntry.model_validate(r) for r in rows[:limit]], has_more=has_more)


@app.delete("/chat/history/{entry_id}", status_code=204)
def delete_chat_history(entry_id: str, x_user_id: str = Header(default="anonymous"), db: Session = Depends(get_db)):
    """Owner-scoped: an entry that doesn't belong to the caller 404s exactly like a missing one
    — never reveals that a DIFFERENT user's history entry exists."""
    row = db.get(ChatHistory, entry_id)
    if row is None or row.user_id != x_user_id:
        raise HTTPException(404, detail="history entry not found")
    db.delete(row)
    db.commit()
    return Response(status_code=204)


def _derive_title(question: str, max_len: int = 60) -> str:
    q = " ".join(question.split())  # collapse internal whitespace/newlines for a clean title
    return q if len(q) <= max_len else q[: max_len - 1].rstrip() + "…"


@app.get("/chat/conversations", response_model=ConversationList)
def list_conversations(x_user_id: str = Header(default="anonymous"), db: Session = Depends(get_db)):
    """Every one of the caller's threads, newest-activity-first. Grouped in Python rather than a
    SQL aggregation — simpler and plenty fast at this app's actual data scale (this is a personal
    knowledge-base history, not a multi-tenant analytics table), same pragmatic-over-clever
    choice the rest of this service makes (e.g. sync_meetings' plain loop)."""
    rows = (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == x_user_id)
        .order_by(ChatHistory.created_at.asc())
        .all()
    )
    by_conv: dict = {}
    for r in rows:
        c = by_conv.setdefault(r.conversation_id, {"first_question": r.question, "last_updated": r.created_at})
        c["last_updated"] = r.created_at  # rows arrive oldest-first, so the last write wins = most recent
    summaries = [
        ConversationSummary(conversation_id=cid, title=_derive_title(c["first_question"]), last_updated=c["last_updated"])
        for cid, c in by_conv.items()
    ]
    summaries.sort(key=lambda s: s.last_updated, reverse=True)
    return ConversationList(conversations=summaries)


@app.get("/chat/conversations/{conversation_id}", response_model=ChatHistoryPage)
def get_conversation(conversation_id: str, x_user_id: str = Header(default="anonymous"), db: Session = Depends(get_db)):
    """The full thread, oldest message first (reads top-to-bottom like the chat itself).
    Owner-scoped the same anti-enumeration way as everything else here: a conversation_id that
    exists but belongs to someone else returns the same 404 as one that doesn't exist at all."""
    rows = (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == x_user_id, ChatHistory.conversation_id == conversation_id)
        .order_by(ChatHistory.created_at.asc())
        .all()
    )
    if not rows:
        raise HTTPException(404, detail="conversation not found")
    return ChatHistoryPage(entries=[ChatHistoryEntry.model_validate(r) for r in rows], has_more=False)


@app.delete("/chat/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, x_user_id: str = Header(default="anonymous"), db: Session = Depends(get_db)):
    """Deletes every message in the thread. Owner-scoped via the same filter as the read path —
    a conversation_id belonging to someone else deletes nothing and 404s, same as a missing one."""
    deleted = (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == x_user_id, ChatHistory.conversation_id == conversation_id)
        .delete(synchronize_session=False)
    )
    db.commit()
    if not deleted:
        raise HTTPException(404, detail="conversation not found")
    return Response(status_code=204)


@app.get("/files/{filename}")
def download_file(filename: str):
    path = os.path.join(docgen.GEN_DIR, filename)
    if not os.path.isfile(path):
        raise HTTPException(404, detail="file not found")
    return FileResponse(path, filename=filename)
