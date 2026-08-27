"""Pydantic response models for knowledge-graph's read endpoints."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class PersonOut(BaseModel):
    person_id: str
    name: Optional[str] = None
    # Nullable: a bot-observed-only person (a Teams roster name with no calendar invite at all —
    # see models.py::Person's docstring) has no email; the platform UI never gives the bot one.
    email: Optional[str] = None

    model_config = {"from_attributes": True}


class MeetingOut(BaseModel):
    meeting_id: str
    title: Optional[str] = None
    date: Optional[datetime] = None
    platform: Optional[str] = None
    project_id: Optional[str] = None

    model_config = {"from_attributes": True}


class MeetingSummaryOut(MeetingOut):
    """A `MeetingOut` decorated with a display-only attendee count, computed at query time in
    `graph_home()` (same convention as PersonSummaryOut above). Used only for
    `GraphHomeOut.meetings`, so the "All Meetings" list can show an attendee count without a
    per-meeting detail call."""

    attendee_count: int = 0


class DecisionOut(BaseModel):
    decision_id: str
    meeting_id: Optional[str] = None
    project_id: Optional[str] = None
    text: str
    source_type: str

    model_config = {"from_attributes": True}


class ActionItemOut(BaseModel):
    item_id: str
    meeting_id: Optional[str] = None
    project_id: Optional[str] = None
    text: str
    assigned_person_id: Optional[str] = None
    due_date: Optional[datetime] = None
    source_type: str

    model_config = {"from_attributes": True}


class ActionItemWithMeetingOut(ActionItemOut):
    meeting_title: Optional[str] = None
    meeting_date: Optional[datetime] = None


class DecisionWithMeetingOut(DecisionOut):
    meeting_title: Optional[str] = None
    meeting_date: Optional[datetime] = None


class MeetingDetailOut(BaseModel):
    meeting: MeetingOut
    attendees: List[PersonOut]
    decisions: List[DecisionOut]
    action_items: List[ActionItemOut]


class SyncResultOut(BaseModel):
    ingested: List[dict]
    not_ready_yet: List[str]
    already_ingested_skipped: int


class ProjectOut(BaseModel):
    project_id: str
    name: str

    model_config = {"from_attributes": True}


class PersonSummaryOut(PersonOut):
    """A `PersonOut` decorated with display-only counts, computed at query time in
    `graph_home()` (never stored on Person) — same "join for display" convention as
    ActionItemWithMeetingOut/ReviewFactOut elsewhere in this file. Used only for
    `GraphHomeOut.people`, so the "All People" list can show "N meetings, M tasks" without an
    extra round-trip per person."""

    meeting_count: int = 0
    action_item_count: int = 0


class FactOut(BaseModel):
    fact_id: str
    subject_text: str
    relationship: str
    object_text: str
    source_document_id: str
    confidence_score: float
    state: str  # "linked" | "review" | "unlinked"
    linked_entity_type: Optional[str] = None
    linked_entity_id: Optional[str] = None
    created_at: datetime
    # Display-only, resolved at query time via kb_client.fetch_filenames() (never stored on
    # Fact) — the EXACT filename knowledge-base's own GET /documents returns, i.e. identical to
    # what Sources displays for the same document, not a re-derived copy that could drift from
    # it. None if the source document is gone (shouldn't happen once prune_orphaned_facts has
    # run) or knowledge-base was unreachable when this was resolved.
    source_filename: Optional[str] = None

    model_config = {"from_attributes": True}


class FactSyncResultOut(BaseModel):
    ingested: List[dict]
    already_ingested_skipped: int
    pruned_orphaned_facts: dict


# ── /graph/* (COR-10 §3-4: the hybrid graph's own query surface) ─────────────────────────

class GraphHomeOut(BaseModel):
    """`GET /graph` — everything the "Graph home" view needs in one call: every known person,
    meeting, project (regardless of whether they have any relationships yet — the whole point of
    the home view is to list them all as click-in entry points), and every generic fact of every
    state (the frontend badges each by its own state/confidence; nothing is filtered out here)."""

    people: List[PersonSummaryOut]
    meetings: List[MeetingSummaryOut]
    projects: List[ProjectOut]
    facts: List[FactOut]


class PersonGraphOut(BaseModel):
    """`GET /graph/person/{id}` — every connection this person has, across the whole graph."""

    person: PersonOut
    meetings: List[MeetingOut]  # attended
    co_attendees: List[PersonOut]  # people who share at least one meeting with this person
    decisions: List[DecisionOut]  # from meetings this person attended
    action_items: List[ActionItemOut]  # assigned to this person


class MeetingGraphOut(BaseModel):
    """`GET /graph/meeting/{id}` — project + attendees + decisions + action items."""

    meeting: MeetingOut
    project: Optional[ProjectOut] = None
    attendees: List[PersonOut]
    decisions: List[DecisionOut]
    action_items: List[ActionItemOut]


class ProjectGraphOut(BaseModel):
    """`GET /graph/project/{id}` — structured meeting data PLUS any confidently-linked generic
    facts (state="linked" facts whose linked_entity_type="project" points here). Medium/low
    confidence facts (state="review"/"unlinked") deliberately do NOT appear — only a human
    confirming a review-queue guess, or the extractor's own >= the link threshold, promotes a
    fact into this list."""

    project: ProjectOut
    meetings: List[MeetingOut]
    decisions: List[DecisionOut]
    action_items: List[ActionItemOut]
    linked_facts: List[FactOut]


class ReviewFactOut(FactOut):
    """A `state="review"` fact, decorated with a display-only guessed-match name resolved at
    query time (never stored on Fact itself — same "join for display" convention as
    ActionItemWithMeetingOut/DecisionWithMeetingOut adding meeting_title/meeting_date) so the
    review queue can show it without a second round-trip from the frontend. `source_filename` is
    inherited from FactOut now — every fact carries it, not just review-state ones."""

    guessed_match_name: Optional[str] = None


class ResolveFactIn(BaseModel):
    confirm: bool
