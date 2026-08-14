"""ORM models for knowledge-base's own document registry and chat history."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Index, Integer, String, Text

from .db import Base


def _new_id() -> str:
    return uuid.uuid4().hex


class Document(Base):
    """One row per document in the Sources list — status tracking + the metadata attached to
    every one of its chunks in the vector store (document_id, filename, file_type, upload_date).
    meeting_id/project_id are present but nullable — project tagging isn't built yet.

    `source` distinguishes a manually uploaded file from one saved automatically when Chat
    generates a document — "uploaded" | "generated_chat". Same table, same status pipeline, same
    retrieval; this is purely a badge/provenance field, not a different code path. Defaults to
    "uploaded" so every pre-existing row (created before this column existed) reads correctly
    without a backfill."""

    __tablename__ = "documents"

    id = Column(String, primary_key=True, default=_new_id)
    filename = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # pdf | docx | pptx | xlsx | txt
    status = Column(String, nullable=False, default="processing")  # processing | ready | failed
    error_message = Column(Text, nullable=True)
    chunk_count = Column(Integer, nullable=True)  # set once ready
    upload_date = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    meeting_id = Column(String, nullable=True)
    project_id = Column(String, nullable=True)
    source = Column(String, nullable=False, default="uploaded")  # "uploaded" | "generated_chat"
    # SHA-256 of the file's actual bytes, computed at upload time — duplicate detection keys on
    # THIS, never on filename (two different files can share a name; the same file can be
    # re-uploaded under a different name). Nullable: rows created before this column existed have
    # no hash until backfilled (see main.py's `_backfill_content_hashes`), and a row whose file
    # already predates the storage fix has nothing left to hash — both stay NULL forever, which is
    # correct, not a bug: NULL never matches NULL in a `content_hash == x` lookup (x is always a
    # real hex digest), so those rows simply never participate in dedup, same as they already
    # can't be opened/previewed.
    content_hash = Column(String, nullable=True, index=True)


class ChatHistory(Base):
    """One row per FINAL /chat response — an intermediate "ambiguous" (candidates-only) response
    is never persisted here, only the eventual answered/refused outcome once scope is resolved,
    per the brief. `user_id` is trusted from the caller's `x-user-id` header (the same same-host
    direct-trust pattern meeting-api/notes-generation already use for each other — see
    meeting_client.py) — knowledge-base has no identity system of its own; the terminal resolves
    the real identity from its auth cookie and passes it through.

    `conversation_id` groups a sequence of rows into one ChatGPT-style thread. The CLIENT decides
    whether to continue a thread: it sends the SAME conversation_id on follow-ups (kept in its own
    in-memory state) or omits it after "+ New Chat" to start a fresh one — the server has no
    session concept of its own, it just mints a new id when none is given (see /chat)."""

    __tablename__ = "chat_history"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, nullable=False)
    conversation_id = Column(String, nullable=False, default=_new_id)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    citations = Column(JSON, nullable=False, default=list)
    resolved_scope = Column(JSON, nullable=True)  # {"meetings": [...], "documents": [...]} or null (global)
    status = Column(String, nullable=False)  # "answered" | "refused"
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_chat_history_user_created", "user_id", "created_at"),
        Index("ix_chat_history_user_conv_created", "user_id", "conversation_id", "created_at"),
    )
