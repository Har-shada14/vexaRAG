"""knowledge-graph — entities (person/meeting/project) and the decision/action_item facts
extracted from them, plus the relationships between them (COR-10).

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and of every other
custom-backend service — no shared imports, no shared process.

TRIGGER ARCHITECTURE — why polling, not a webhook, and why this is a real constraint rather than
a stylistic choice:

notes-generation's own automatic trigger is Vexa's `meeting.completed` webhook, registered via
admin-api's `PUT /user/webhook` — but that registration is a SINGLE `webhook_url` per account
(one JSONB field, not a list). notes-generation already holds that one slot. This service could
only ALSO receive that same push in one of two ways: (a) modify notes-generation to relay the
event onward after it finishes — forbidden by this task's own boundary (notes-generation is not
to be touched), or (b) re-register the single webhook_url away from notes-generation to point
here instead — which would silently break notes-generation's own automatic trigger, the exact
"working webhook/tunnel setup" this task explicitly doesn't want disturbed.

So instead: this service polls, mirroring a pattern that already exists in this exact codebase —
knowledge-base's own `sync_meetings` (list completed meetings from meeting-api, fetch
notes-generation's output per meeting, skip what's already processed). The one improvement made
here over that precedent: an explicit `ingested_meeting` ledger instead of inferring "already
done" from whether any fact row exists — a meeting with genuinely EMPTY decisions/action_items
would otherwise never satisfy that check and get re-fetched from notes-generation forever (see
models.py's IngestedMeeting docstring).

Net effect: automatic, zero-manual-action ingestion (the background loop below), a small latency
window (one poll interval) instead of an instant push, and — the actual point — notes-generation
stays completely untouched and its own trigger keeps working exactly as it did before this
service existed.
"""
import asyncio
import logging
import os

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import extraction, fact_extraction, kb_client
from .db import Base, SessionLocal, engine, get_db
from .models import ActionItem, Decision, Fact, Meeting, Person, Project, meeting_attendee
from .schemas import (
    ActionItemWithMeetingOut, DecisionWithMeetingOut, FactOut, FactSyncResultOut, GraphHomeOut,
    MeetingDetailOut, MeetingGraphOut, MeetingOut, MeetingSummaryOut, PersonGraphOut, PersonOut,
    PersonSummaryOut, ProjectGraphOut, ResolveFactIn, ReviewFactOut, SyncResultOut,
)
from .rbac import seed_standard_departments, seed_default_rbac_rules
from .routes_rbac import router as rbac_router
from .routes_meetings import router as meetings_router

logger = logging.getLogger("knowledge-graph")

# Create all database tables (existing + RBAC)
# Note: RBAC models use the same Base, so this creates all tables
try:
    Base.metadata.create_all(bind=engine, checkfirst=True)
except Exception as e:
    # If tables already exist, that's fine - continue
    logger.debug("Database tables initialization: %s", e)

POLL_INTERVAL_SECONDS = int(os.environ.get("KG_POLL_INTERVAL_SECONDS", "20"))


# Initialize RBAC system (seed departments and rules)
def _initialize_rbac():
    """Initialize RBAC on startup."""
    try:
        db = SessionLocal()
        try:
            seed_standard_departments(db)
            seed_default_rbac_rules(db)
            logger.info("RBAC system initialized: standard departments and rules seeded")
        finally:
            db.close()
    except Exception as e:
        logger.warning("RBAC initialization failed: %s", e)


async def _poll_loop() -> None:
    while True:
        try:
            db = SessionLocal()
            try:
                result = await extraction.sync_all(db)
                if result["ingested"]:
                    logger.info("poll: ingested %d meeting(s): %s", len(result["ingested"]),
                                [m["meeting_id"] for m in result["ingested"]])
            finally:
                db.close()
        except Exception as e:  # noqa: BLE001 — one bad poll must never kill the loop
            logger.warning("meeting sync cycle failed (will retry next interval): %s", e)

        # A second, independent sync in the SAME loop/interval — deliberately not its own
        # asyncio.create_task: one poll loop, one place to reason about cadence, and a failure
        # in either sync (caught individually above/below) never prevents the other from running.
        try:
            db = SessionLocal()
            try:
                fact_result = await fact_extraction.sync_facts(db)
                if fact_result["ingested"]:
                    logger.info("poll: extracted facts from %d document(s): %s",
                                len(fact_result["ingested"]),
                                [d["document_id"] for d in fact_result["ingested"]])
            finally:
                db.close()
        except Exception as e:  # noqa: BLE001
            logger.warning("fact-extraction cycle failed (will retry next interval): %s", e)

        await asyncio.sleep(POLL_INTERVAL_SECONDS)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Initialize RBAC on startup
    _initialize_rbac()

    # Start background polling loop
    task = asyncio.create_task(_poll_loop())
    yield
    task.cancel()


app = FastAPI(title="knowledge-graph", lifespan=_lifespan)

# Add CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (dev only)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register RBAC routes
app.include_router(rbac_router)
app.include_router(meetings_router)

# Mount static files (frontend UI)
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    logger.info("Static files mounted at /static")


@app.get("/")
def root():
    """Serve frontend UI."""
    app_dir = os.path.dirname(os.path.abspath(__file__))
    index_path = os.path.join(app_dir, "static", "index.html")
    logger.debug(f"Attempting to serve index from: {index_path}")
    if os.path.exists(index_path):
        logger.debug(f"Serving index.html from {index_path}")
        return FileResponse(index_path, media_type="text/html")
    logger.warning(f"index.html not found at {index_path}")
    return {"message": "Knowledge Graph Service", "ui": "/static/index.html"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "knowledge-graph"}


@app.post("/sync", response_model=SyncResultOut)
async def sync_now(db: Session = Depends(get_db)):
    """Manual trigger — runs the exact same pass the background poller runs on its own every
    POLL_INTERVAL_SECONDS. Exists for on-demand testing/backfill; the automatic path doesn't need
    it."""
    return await extraction.sync_all(db)


@app.post("/sync/facts", response_model=FactSyncResultOut)
async def sync_facts_now(db: Session = Depends(get_db)):
    """Manual trigger for the fact-extraction pass — same relationship to the poller's automatic
    fact sync as `POST /sync` has to the meeting sync above."""
    return await fact_extraction.sync_facts(db)


# ── query endpoints (COR-10 §3) ───────────────────────────────────────────────────────

@app.get("/people", response_model=list[PersonOut])
def list_people(db: Session = Depends(get_db)):
    return db.query(Person).order_by(Person.email).all()


@app.get("/people/{person_id}/action-items", response_model=list[ActionItemWithMeetingOut])
def person_action_items(person_id: str, db: Session = Depends(get_db)):
    """"What has person X been assigned across all meetings" — action_item -> person, joined
    with meeting for context (title/date) rather than a bare list of item ids."""
    if db.get(Person, person_id) is None:
        raise HTTPException(status_code=404, detail=f"no person with id '{person_id}'")
    rows = (
        db.query(ActionItem, Meeting)
        .outerjoin(Meeting, ActionItem.meeting_id == Meeting.meeting_id)
        .filter(ActionItem.assigned_person_id == person_id)
        .order_by(Meeting.date.desc().nullslast())
        .all()
    )
    return [
        ActionItemWithMeetingOut(
            item_id=item.item_id, meeting_id=item.meeting_id, project_id=item.project_id,
            text=item.text, assigned_person_id=item.assigned_person_id, due_date=item.due_date,
            source_type=item.source_type,
            meeting_title=meeting.title if meeting else None,
            meeting_date=meeting.date if meeting else None,
        )
        for item, meeting in rows
    ]


@app.get("/projects/{project_id}/decisions", response_model=list[DecisionWithMeetingOut])
def project_decisions(project_id: str, db: Session = Depends(get_db)):
    """"What decisions came from project Y" — decision -> meeting -> project. Genuinely
    queryable today even though nothing upstream tags a meeting with a project yet (no
    meeting.project_id is ever set by extraction.py) — this will start returning real rows the
    moment project tagging exists, with no change needed here."""
    rows = (
        db.query(Decision, Meeting)
        .outerjoin(Meeting, Decision.meeting_id == Meeting.meeting_id)
        .filter(Decision.project_id == project_id)
        .order_by(Meeting.date.desc().nullslast())
        .all()
    )
    return [
        DecisionWithMeetingOut(
            decision_id=d.decision_id, meeting_id=d.meeting_id, project_id=d.project_id,
            text=d.text, source_type=d.source_type,
            meeting_title=m.title if m else None, meeting_date=m.date if m else None,
        )
        for d, m in rows
    ]


@app.get("/meetings", response_model=list[MeetingOut])
def list_meetings(db: Session = Depends(get_db)):
    """Every meeting the graph actually knows about (i.e. has been ingested — see
    IngestedMeeting) — newest first. Backs the frontend's "browse by meeting" list; added
    alongside the single-meeting detail endpoint rather than assuming a UI would enumerate ids
    some other way."""
    return db.query(Meeting).order_by(Meeting.date.desc().nullslast()).all()


@app.get("/meetings/{meeting_id}", response_model=MeetingDetailOut)
def meeting_detail(meeting_id: str, db: Session = Depends(get_db)):
    """The full extracted graph for one meeting — attendees + decisions + action_items — mainly
    useful for verifying ingestion (this is what the end-to-end evidence in README.md/the test
    suite actually reads back)."""
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail=f"no meeting with id '{meeting_id}'")
    attendee_ids = [row.person_id for row in
                    db.query(meeting_attendee).filter(meeting_attendee.c.meeting_id == meeting_id).all()]
    attendees = db.query(Person).filter(Person.person_id.in_(attendee_ids)).all() if attendee_ids else []
    decisions = db.query(Decision).filter(Decision.meeting_id == meeting_id).all()
    action_items = db.query(ActionItem).filter(ActionItem.meeting_id == meeting_id).all()
    return MeetingDetailOut(meeting=meeting, attendees=attendees, decisions=decisions, action_items=action_items)


# ── /graph/* — the hybrid graph's own click-through query surface (COR-10 §3-4) ──────────
# Additive alongside the /people, /meetings, /projects/{id}/decisions endpoints above: those
# stay exactly as they were (still used by tests), these are the new surface the terminal's
# "Graph" click-through UI (breadcrumb navigation, Graph home, Review queue) is actually built
# against.

def _attended_meeting_ids(db: Session, person_id: str) -> list[str]:
    return [row.meeting_id for row in
            db.query(meeting_attendee).filter(meeting_attendee.c.person_id == person_id).all()]


@app.get("/graph", response_model=GraphHomeOut)
async def graph_home(db: Session = Depends(get_db)):
    """"Graph home": every known person/meeting/project as a click-in entry point, plus every
    generic fact of every state (the frontend badges each by its own state — nothing filtered).

    People are decorated with display-only meeting/action-item counts (two grouped queries,
    not N+1 per-person calls) so the "All People" list can show "N meetings, M tasks" without
    a second round-trip — see PersonSummaryOut's own docstring. Facts are decorated with
    source_filename (one batched kb_client.fetch_filenames call, same helper graph_facts_review
    already used) — the exact filename Sources displays for that document, so Generic Facts can
    never show a name that drifts from it."""
    people = db.query(Person).order_by(Person.email).all()
    meetings = db.query(Meeting).order_by(Meeting.date.desc().nullslast()).all()

    meeting_counts_by_person = dict(
        db.query(meeting_attendee.c.person_id, func.count(meeting_attendee.c.meeting_id))
        .group_by(meeting_attendee.c.person_id)
        .all()
    )
    action_item_counts = dict(
        db.query(ActionItem.assigned_person_id, func.count(ActionItem.item_id))
        .filter(ActionItem.assigned_person_id.isnot(None))
        .group_by(ActionItem.assigned_person_id)
        .all()
    )
    attendee_counts_by_meeting = dict(
        db.query(meeting_attendee.c.meeting_id, func.count(meeting_attendee.c.person_id))
        .group_by(meeting_attendee.c.meeting_id)
        .all()
    )

    facts = db.query(Fact).order_by(Fact.created_at.desc()).all()
    filenames = await kb_client.fetch_filenames([f.source_document_id for f in facts])

    return GraphHomeOut(
        people=[
            PersonSummaryOut(
                **PersonOut.model_validate(p).model_dump(),
                meeting_count=meeting_counts_by_person.get(p.person_id, 0),
                action_item_count=action_item_counts.get(p.person_id, 0),
            )
            for p in people
        ],
        meetings=[
            MeetingSummaryOut(
                **MeetingOut.model_validate(m).model_dump(),
                attendee_count=attendee_counts_by_meeting.get(m.meeting_id, 0),
            )
            for m in meetings
        ],
        projects=db.query(Project).order_by(Project.name).all(),
        facts=[
            FactOut(**FactOut.model_validate(f).model_dump(exclude={"source_filename"}),
                    source_filename=filenames.get(f.source_document_id))
            for f in facts
        ],
    )


@app.get("/graph/person/{person_id}", response_model=PersonGraphOut)
def graph_person(person_id: str, db: Session = Depends(get_db)):
    """Every connection this person has: meetings attended, co-attendees (people who share at
    least one of those meetings), decisions from those meetings, and their own assigned action
    items."""
    person = db.get(Person, person_id)
    if person is None:
        raise HTTPException(status_code=404, detail=f"no person with id '{person_id}'")

    meeting_ids = _attended_meeting_ids(db, person_id)
    meetings = (
        db.query(Meeting).filter(Meeting.meeting_id.in_(meeting_ids)).order_by(Meeting.date.desc().nullslast()).all()
        if meeting_ids else []
    )

    co_attendee_ids: set[str] = set()
    if meeting_ids:
        for row in db.query(meeting_attendee).filter(meeting_attendee.c.meeting_id.in_(meeting_ids)).all():
            if row.person_id != person_id:
                co_attendee_ids.add(row.person_id)
    co_attendees = db.query(Person).filter(Person.person_id.in_(co_attendee_ids)).all() if co_attendee_ids else []

    decisions = db.query(Decision).filter(Decision.meeting_id.in_(meeting_ids)).all() if meeting_ids else []
    action_items = db.query(ActionItem).filter(ActionItem.assigned_person_id == person_id).all()

    return PersonGraphOut(person=person, meetings=meetings, co_attendees=co_attendees,
                           decisions=decisions, action_items=action_items)


@app.get("/graph/meeting/{meeting_id}", response_model=MeetingGraphOut)
def graph_meeting(meeting_id: str, db: Session = Depends(get_db)):
    """Project + attendees + decisions + action items — the same shape as GET /meetings/{id}
    above, plus the meeting's project (None if untagged, honestly — see Meeting.project_id's own
    docstring)."""
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail=f"no meeting with id '{meeting_id}'")

    project = db.get(Project, meeting.project_id) if meeting.project_id else None
    attendee_ids = [row.person_id for row in
                    db.query(meeting_attendee).filter(meeting_attendee.c.meeting_id == meeting_id).all()]
    attendees = db.query(Person).filter(Person.person_id.in_(attendee_ids)).all() if attendee_ids else []
    decisions = db.query(Decision).filter(Decision.meeting_id == meeting_id).all()
    action_items = db.query(ActionItem).filter(ActionItem.meeting_id == meeting_id).all()

    return MeetingGraphOut(meeting=meeting, project=project, attendees=attendees,
                            decisions=decisions, action_items=action_items)


@app.get("/graph/project/{project_id}", response_model=ProjectGraphOut)
async def graph_project(project_id: str, db: Session = Depends(get_db)):
    """Meetings, decisions, action items PLUS linked generic facts. "Meetings" is the union of
    meetings directly tagged to this project (Meeting.project_id) and meetings referenced by one
    of this project's own decisions/action_items — a decision can be tagged to a project directly
    without its meeting also being tagged (independent nullable columns, per models.py), so
    relying on only one direction would silently drop real rows once project tagging exists."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"no project with id '{project_id}'")

    decisions = db.query(Decision).filter(Decision.project_id == project_id).all()
    action_items = db.query(ActionItem).filter(ActionItem.project_id == project_id).all()

    meetings_direct = db.query(Meeting).filter(Meeting.project_id == project_id).all()
    direct_ids = {m.meeting_id for m in meetings_direct}
    referenced_ids = {d.meeting_id for d in decisions if d.meeting_id} | {a.meeting_id for a in action_items if a.meeting_id}
    extra_ids = referenced_ids - direct_ids
    extra_meetings = db.query(Meeting).filter(Meeting.meeting_id.in_(extra_ids)).all() if extra_ids else []

    linked_facts = (
        db.query(Fact)
        .filter(Fact.state == "linked", Fact.linked_entity_type == "project", Fact.linked_entity_id == project_id)
        .order_by(Fact.created_at.desc())
        .all()
    )
    filenames = await kb_client.fetch_filenames([f.source_document_id for f in linked_facts])

    return ProjectGraphOut(
        project=project, meetings=[*meetings_direct, *extra_meetings],
        decisions=decisions, action_items=action_items,
        linked_facts=[
            FactOut(**FactOut.model_validate(f).model_dump(exclude={"source_filename"}),
                    source_filename=filenames.get(f.source_document_id))
            for f in linked_facts
        ],
    )


def _entity_name(db: Session, entity_type: Optional[str], entity_id: Optional[str]) -> Optional[str]:
    if entity_type is None or entity_id is None:
        return None
    if entity_type == "project":
        row = db.get(Project, entity_id)
        return row.name if row else None
    if entity_type == "meeting":
        row = db.get(Meeting, entity_id)
        return row.title if row else None
    if entity_type == "person":
        row = db.get(Person, entity_id)
        return row.name if row else None
    return None


@app.get("/graph/facts/review", response_model=list[ReviewFactOut])
async def graph_facts_review(db: Session = Depends(get_db)):
    """Every `state="review"` fact — medium-confidence extractions awaiting a human's
    confirm/reject via POST /graph/facts/{id}/resolve. Decorated with a display-only source
    filename and guessed-match name (never stored on Fact — resolved at query time, same
    "join for display" convention as the meeting_title/meeting_date fields elsewhere in this
    file)."""
    facts = db.query(Fact).filter(Fact.state == "review").order_by(Fact.created_at.desc()).all()
    filenames = await kb_client.fetch_filenames([f.source_document_id for f in facts])
    return [
        ReviewFactOut(
            **FactOut.model_validate(f).model_dump(exclude={"source_filename"}),
            source_filename=filenames.get(f.source_document_id),
            guessed_match_name=_entity_name(db, f.linked_entity_type, f.linked_entity_id),
        )
        for f in facts
    ]


@app.post("/graph/facts/{fact_id}/resolve", response_model=FactOut)
def graph_resolve_fact(fact_id: str, body: ResolveFactIn, db: Session = Depends(get_db)):
    """Confirms or rejects a review-queue fact's guessed match. Confirmed -> "linked", keeping
    the guess already stored on linked_entity_type/id. Rejected -> "unlinked", clearing it — an
    unlinked fact carries no guess, consistent with how a fresh sub-0.4 extraction is stored."""
    fact = db.get(Fact, fact_id)
    if fact is None:
        raise HTTPException(status_code=404, detail=f"no fact with id '{fact_id}'")

    if body.confirm:
        fact.state = "linked"
    else:
        fact.state = "unlinked"
        fact.linked_entity_type = None
        fact.linked_entity_id = None
    db.commit()
    return fact
