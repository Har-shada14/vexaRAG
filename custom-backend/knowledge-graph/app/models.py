"""ORM models for the knowledge graph — entities (person/meeting/project) and the
decision/action_item facts extracted from them, plus the relationships between them (COR-10).

Every entity/fact table uses a `uuid.uuid4().hex` string PK (knowledge-base's `_new_id()`
pattern), except `Meeting`, which is keyed directly by `meeting_id` = the native_meeting_id —
the same convention notes-generation's own `MeetingNote` table already uses, so a meeting's id is
identical across both services with no translation needed.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, String, Table, Text
from sqlalchemy.orm import relationship

from .db import Base


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Source types a decision/action_item can come from. Only "meeting" is actually populated today —
# the rest are reserved so future ingestion can plug into these SAME tables later without a schema
# change, per the brief. Deliberately a plain string column (see Decision/ActionItem.source_type
# below), not a DB-level enum: adding a new value to a Postgres ENUM type is a real migration; a
# plain string with this list as documentation is not. Extend this list (and add whatever new
# source-specific nullable reference column that source needs, e.g. chat_message_id for
# teams_chat) only once that source is actually built — none of the placeholders below have a
# reference column yet, on purpose, since none of them exist yet either.
KNOWN_SOURCE_TYPES = [
    "meeting",       # built
    "teams_chat", "git_repo", "video", "database", "code", "web_search", "image", "audio",  # not built
]
DEFAULT_SOURCE_TYPE = "meeting"


class Person(Base):
    """One row per distinct attendee/assignee. Two identity tiers, in order of reliability:

    1. Calendar-sourced (``meeting_client.fetch_attendees``, email present) — deduplicated by
       ``email``, a stable, collision-free identifier.
    2. Bot-observed-only (``meeting_client.fetch_observed_attendee_names``, e.g. a Teams roster
       name the bot itself read off the meeting UI) — NO email exists for this signal at all, so
       ``email`` is nullable and these rows dedupe by case-insensitive exact NAME match instead
       (``extraction._get_or_create_person_by_name_only``). This is a real, weaker identity
       signal than email: two different real people sharing a display name collide here. Stated
       plainly, not hidden — it is the best available signal when no email exists, not a claim
       of email-grade reliability. A bot-observed name that happens to match an EXISTING
       email-having person (e.g. Dipali was already a calendar attendee elsewhere) resolves to
       that same person rather than creating a second, email-less row.

    Postgres allows multiple NULL values in a UNIQUE column (NULL is never equal to NULL), so
    any number of name-only, email-less rows can coexist without violating the email uniqueness
    calendar-sourced persons still rely on.
    """

    __tablename__ = "person"

    person_id = Column(String, primary_key=True, default=_new_id)
    name = Column(String, nullable=True)
    email = Column(String, unique=True, index=True, nullable=True)


class Meeting(Base):
    """One row per meeting that notes-generation has actually produced notes for — extraction
    only creates this once `GET /notes/{id}` returns something (see extraction.py), never
    speculatively for a merely-completed-but-not-yet-summarized meeting.

    `project_id` is nullable and, for now, always null: project tagging isn't built anywhere
    upstream yet (meeting-api has no such concept), so there is no real value to put here — the
    column exists ready for whenever that tagging exists, per the brief."""

    __tablename__ = "meeting"

    meeting_id = Column(String, primary_key=True)  # = native_meeting_id, matches notes-generation
    title = Column(String, nullable=True)
    date = Column(DateTime(timezone=True), nullable=True)
    platform = Column(String, nullable=True)
    project_id = Column(String, ForeignKey("project.project_id"), nullable=True)


class Project(Base):
    """Exists ready for meeting/decision/action_item project-tagging that isn't wired up
    anywhere upstream yet — no extraction path creates rows here today."""

    __tablename__ = "project"

    project_id = Column(String, primary_key=True, default=_new_id)
    name = Column(String, nullable=False)


# meeting <-attended- person, a plain junction table (no extra columns needed today).
meeting_attendee = Table(
    "meeting_attendee", Base.metadata,
    Column("meeting_id", String, ForeignKey("meeting.meeting_id"), primary_key=True),
    Column("person_id", String, ForeignKey("person.person_id"), primary_key=True),
)


class Decision(Base):
    """One row per decision, extracted verbatim (no rewriting) from notes-generation's own
    `decisions: list[str]` — a decision has no title/owner/date of its own in that output, only
    text, so that's all this table has beyond its foreign keys.

    `meeting_id` is nullable — for a `source_type="meeting"` row (the only kind that exists
    today) it's always populated, but it is itself a source-specific reference column in the same
    sense as a future `chat_message_id`/`repo_commit_id` would be: a decision from a source that
    isn't a meeting wouldn't have one. `project_id` is nullable for the reason given on
    `Meeting.project_id` above."""

    __tablename__ = "decision"

    decision_id = Column(String, primary_key=True, default=_new_id)
    meeting_id = Column(String, ForeignKey("meeting.meeting_id"), nullable=True)
    project_id = Column(String, ForeignKey("project.project_id"), nullable=True)
    text = Column(Text, nullable=False)
    source_type = Column(String, nullable=False, default=DEFAULT_SOURCE_TYPE)

    __table_args__ = (
        Index("ix_decision_meeting_id", "meeting_id"),
        Index("ix_decision_project_id", "project_id"),
    )


class ActionItem(Base):
    """One row per action item, from notes-generation's own `action_items:
    list[{"item": str, "owner": str|None}]`. `owner` there is a free-text name the LLM extracted
    from the transcript — NOT an email, not guaranteed to match any real attendee's name exactly.
    `assigned_person_id` is only populated when extraction can actually match that text against
    one of the meeting's real attendees (see extraction.py's `_match_owner`); otherwise it stays
    null rather than guessing. `due_date` is nullable because notes-generation's own output has no
    such field at all today — nothing currently populates it; the column exists for whenever a
    source (any source, not just meetings) can actually supply one."""

    __tablename__ = "action_item"

    item_id = Column(String, primary_key=True, default=_new_id)
    meeting_id = Column(String, ForeignKey("meeting.meeting_id"), nullable=True)
    project_id = Column(String, ForeignKey("project.project_id"), nullable=True)
    text = Column(Text, nullable=False)
    assigned_person_id = Column(String, ForeignKey("person.person_id"), nullable=True)
    due_date = Column(DateTime(timezone=True), nullable=True)
    source_type = Column(String, nullable=False, default=DEFAULT_SOURCE_TYPE)

    __table_args__ = (
        Index("ix_action_item_meeting_id", "meeting_id"),
        Index("ix_action_item_project_id", "project_id"),
        Index("ix_action_item_assigned_person_id", "assigned_person_id"),
    )


class IngestedMeeting(Base):
    """The sync ledger: one row per meeting whose notes have already been fetched and processed
    (successfully, even if it produced zero decisions/action_items) — an explicit table rather
    than inferring "already done" from whether any Decision/ActionItem row exists for that
    meeting_id (knowledge-base's own sync_meetings does the latter, via "does an embedded chunk
    exist" — but that has a real gap: a meeting with genuinely empty notes never satisfies that
    check and gets re-fetched from notes-generation on every single poll forever). Recording
    completion explicitly, independent of how many facts it produced, closes that gap."""

    __tablename__ = "ingested_meeting"

    meeting_id = Column(String, primary_key=True)
    ingested_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


# Fact resolution states — a plain string column for the same reason KNOWN_SOURCE_TYPES is one
# (see above): the set of valid values is documentation, not a migration-gated DB enum.
FACT_STATE_LINKED = "linked"
FACT_STATE_REVIEW = "review"
FACT_STATE_UNLINKED = "unlinked"
FACT_STATES = [FACT_STATE_LINKED, FACT_STATE_REVIEW, FACT_STATE_UNLINKED]

# Structured entity types a Fact's subject can be fuzzy-matched against — see
# fact_extraction.py::_best_match. Kept as a plain string column (Fact.linked_entity_type) for
# the same reason as everything else in this file: extending it later (e.g. to "decision") is a
# new recognized string, not a migration.
LINKABLE_ENTITY_TYPES = ["project", "meeting", "person"]


class Fact(Base):
    """The generic (subject, relationship, object) triple table — everything an uploaded
    document's content asserts that DOESN'T fit person/meeting/project/decision/action_item.
    Populated by fact_extraction.py's Ollama-backed extraction step, one call per newly-`ready`
    knowledge-base document (see IngestedDocument below for the sync ledger).

    `source_document_id` references knowledge-base's OWN `documents.id` — a different service,
    a different database — so this is deliberately a plain String, not a ForeignKey (there is
    nothing in THIS database's schema for it to reference); same cross-service-reference pattern
    as Meeting.meeting_id referencing notes-generation's MeetingNote.meeting_id by convention only.

    `linked_entity_type`/`linked_entity_id` hold the fuzzy-matched structured entity — for BOTH
    `state="linked"` (confidently, automatically) AND `state="review"` (the same guessed match,
    pending a human's confirm/reject via `POST /graph/facts/{id}/resolve`). A `state="unlinked"`
    fact (confidence too low to guess, or a human explicitly rejected the guess) has both null."""

    __tablename__ = "fact"

    fact_id = Column(String, primary_key=True, default=_new_id)
    subject_text = Column(Text, nullable=False)
    relationship = Column(String, nullable=False)
    object_text = Column(Text, nullable=False)
    source_document_id = Column(String, nullable=False)
    confidence_score = Column(Float, nullable=False)
    state = Column(String, nullable=False, default=FACT_STATE_UNLINKED)
    linked_entity_type = Column(String, nullable=True)
    linked_entity_id = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_fact_state", "state"),
        Index("ix_fact_source_document_id", "source_document_id"),
        Index("ix_fact_linked_entity", "linked_entity_type", "linked_entity_id"),
    )


class IngestedDocument(Base):
    """The fact-extraction sync ledger — one row per knowledge-base document already run through
    extraction (successfully, even if it produced zero facts), mirroring IngestedMeeting exactly
    and for the identical reason: without an explicit ledger, a document whose content yields no
    extractable facts would never satisfy an "already done" check inferred from fact rows, and
    would get re-sent to Ollama on every single poll forever."""

    __tablename__ = "ingested_document"

    document_id = Column(String, primary_key=True)
    ingested_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
