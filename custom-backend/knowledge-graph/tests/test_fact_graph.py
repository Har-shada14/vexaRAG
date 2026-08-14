"""Tests for the generic-fact pipeline (fact_extraction.py) and the /graph/* click-through query
surface (main.py) — COR-10 §2-4. Mirrors test_knowledge_graph.py's own conventions exactly (same
sqlite-in-memory setup, same monkeypatch-the-client style for the one cross-service call each
function makes)."""
import os

os.environ["KG_DATABASE_URL"] = "sqlite:///:memory:"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import fact_extraction, kb_client, main, ollama_client  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    ActionItem, Decision, Fact, IngestedDocument, IngestedMeeting, Meeting, Person, Project,
    meeting_attendee,
)

Base.metadata.create_all(bind=engine)

client = TestClient(main.app)


def _db():
    return SessionLocal()


@pytest.fixture(autouse=True)
def _clean_tables():
    db = _db()
    try:
        db.execute(meeting_attendee.delete())
        for model in (Fact, IngestedDocument, ActionItem, Decision, IngestedMeeting, Meeting, Person, Project):
            db.query(model).delete()
        db.commit()
    finally:
        db.close()
    yield


# ── fact_extraction: JSON parsing ────────────────────────────────────────────────────────

def test_extract_json_array_parses_clean_json():
    raw = '[{"subject": "Acme Corp", "relationship": "owned by", "object": "Enterprise Team"}]'
    assert fact_extraction._extract_json_array(raw) == [
        {"subject": "Acme Corp", "relationship": "owned by", "object": "Enterprise Team"}
    ]


def test_extract_json_array_strips_markdown_fence_and_prose():
    raw = 'Here you go:\n```json\n[{"subject": "X", "relationship": "depends on", "object": "Y"}]\n```\nHope that helps!'
    assert fact_extraction._extract_json_array(raw) == [{"subject": "X", "relationship": "depends on", "object": "Y"}]


def test_extract_json_array_empty_or_malformed_returns_empty_list():
    assert fact_extraction._extract_json_array("not json at all") == []
    assert fact_extraction._extract_json_array("[") == []
    assert fact_extraction._extract_json_array("[]") == []


def test_extract_json_array_drops_incomplete_triples():
    raw = '[{"subject": "X", "relationship": "depends_on"}, {"subject": "A", "relationship": "b", "object": "C"}]'
    assert fact_extraction._extract_json_array(raw) == [{"subject": "A", "relationship": "b", "object": "C"}]


def test_normalize_relationship_slugifies():
    assert fact_extraction._normalize_relationship("Owned By") == "owned_by"
    assert fact_extraction._normalize_relationship("depends_on") == "depends_on"
    assert fact_extraction._normalize_relationship("  ") == "related_to"


# ── fact_extraction: fuzzy matching + state thresholds ──────────────────────────────────

def test_best_match_against_empty_pool_is_none():
    assert fact_extraction.best_match("Anything", []) == (None, None, 0.0)


def test_best_match_prefers_the_closer_candidate():
    db = _db()
    try:
        db.add(Project(project_id="proj1", name="Client Onboarding"))
        db.add(Meeting(meeting_id="m1", title="Q3 Budget Review"))
        db.commit()
        pool = fact_extraction._candidate_pool(db)
    finally:
        db.close()
    entity_type, entity_id, score = fact_extraction.best_match("Client Onboarding", pool)
    assert (entity_type, entity_id) == ("project", "proj1")
    assert score > 0.9


@pytest.mark.parametrize("score,expected", [(0.95, "linked"), (0.85, "linked"), (0.6, "review"), (0.4, "review"), (0.1, "unlinked"), (0.0, "unlinked")])
def test_state_for_score_thresholds(score, expected):
    assert fact_extraction._state_for_score(score) == expected


def test_extract_facts_for_document_assigns_state_and_link_fields():
    db = _db()
    try:
        db.add(Project(project_id="proj1", name="Client Onboarding"))
        db.commit()
        triples = [
            {"subject": "Client Onboarding", "relationship": "owned by", "object": "Enterprise Team"},  # near-exact -> linked
            {"subject": "onboarding project", "relationship": "depends on", "object": "Company X"},  # partial -> review
            {"subject": "printer on 3rd floor", "relationship": "needs", "object": "toner"},  # unrelated -> unlinked
        ]
        created = fact_extraction.extract_facts_for_document(db, document_id="doc1", text="irrelevant", triples=triples)
        db.commit()

        linked = next(f for f in created if f.subject_text == "Client Onboarding")
        assert linked.state == "linked"
        assert linked.linked_entity_type == "project"
        assert linked.linked_entity_id == "proj1"
        assert linked.relationship == "owned_by"
        assert linked.source_document_id == "doc1"

        unrelated = next(f for f in created if f.subject_text == "printer on 3rd floor")
        assert unrelated.state == "unlinked"
        assert unrelated.linked_entity_type is None
        assert unrelated.linked_entity_id is None
    finally:
        db.close()


# ── fact_extraction: sync (ledger, retry-on-no-text, skip-already-ingested) ─────────────

async def test_sync_document_extracts_and_ledgers(monkeypatch):
    async def fake_fetch_text(doc_id):
        return "Client Onboarding is owned by the Enterprise Team." if doc_id == "doc1" else None

    async def fake_generate(prompt):
        return '[{"subject": "Client Onboarding", "relationship": "owned_by", "object": "Enterprise Team"}]'

    monkeypatch.setattr(kb_client, "fetch_document_text", fake_fetch_text)
    monkeypatch.setattr(ollama_client, "generate", fake_generate)

    db = _db()
    try:
        result = await fact_extraction.sync_document(db, document_id="doc1", filename="charter.pdf")
        assert result["status"] == "ingested"
        assert result["facts_created"] == 1
        assert db.query(IngestedDocument).filter(IngestedDocument.document_id == "doc1").first() is not None
        assert db.query(Fact).filter(Fact.source_document_id == "doc1").count() == 1
    finally:
        db.close()


async def test_sync_document_with_no_text_is_not_ledgered(monkeypatch):
    async def fake_fetch_text(doc_id):
        return None

    monkeypatch.setattr(kb_client, "fetch_document_text", fake_fetch_text)

    db = _db()
    try:
        result = await fact_extraction.sync_document(db, document_id="doc-empty", filename="blank.pdf")
        assert result["status"] == "no_text_yet"
        assert db.query(IngestedDocument).filter(IngestedDocument.document_id == "doc-empty").first() is None
    finally:
        db.close()


async def test_sync_document_handles_concurrent_ledger_race(monkeypatch):
    """Reproduces a real race found while live-testing this feature: a slow Ollama call lets two
    sync passes over the SAME document overlap, and the second one's ledger insert hits a real
    UNIQUE constraint violation once the first has already committed. Simulated here by
    pre-seeding the ledger row before calling sync_document — same effect as a concurrent pass
    finishing first, without needing real threads."""
    async def fake_fetch_text(doc_id):
        return "Some extractable text mentioning nothing special."

    async def fake_generate(prompt):
        return '[{"subject": "X", "relationship": "y", "object": "Z"}]'

    monkeypatch.setattr(kb_client, "fetch_document_text", fake_fetch_text)
    monkeypatch.setattr(ollama_client, "generate", fake_generate)

    db = _db()
    try:
        db.add(IngestedDocument(document_id="doc-race"))
        db.commit()

        result = await fact_extraction.sync_document(db, document_id="doc-race", filename="a.pdf")
        assert result["status"] == "already_ingested_concurrently"
        # the redundant extraction's facts were rolled back, not double-committed
        assert db.query(Fact).filter(Fact.source_document_id == "doc-race").count() == 0
    finally:
        db.close()


async def test_sync_facts_skips_already_ingested(monkeypatch):
    calls = {"fetch_text": 0}

    async def fake_fetch_text(doc_id):
        calls["fetch_text"] += 1
        return "Some fact-free filler text with nothing extractable."

    async def fake_generate(prompt):
        return "[]"

    async def fake_list_ready():
        return [{"id": "doc1", "filename": "a.pdf", "file_type": "pdf", "status": "ready"}]

    async def fake_list_all_ids():
        return {"doc1"}

    monkeypatch.setattr(kb_client, "fetch_document_text", fake_fetch_text)
    monkeypatch.setattr(ollama_client, "generate", fake_generate)
    monkeypatch.setattr(kb_client, "list_ready_documents", fake_list_ready)
    monkeypatch.setattr(kb_client, "list_all_document_ids", fake_list_all_ids)

    db = _db()
    try:
        r1 = await fact_extraction.sync_facts(db)
        assert len(r1["ingested"]) == 1
        assert calls["fetch_text"] == 1

        r2 = await fact_extraction.sync_facts(db)
        assert r2["already_ingested_skipped"] == 1
        assert r2["ingested"] == []
        assert calls["fetch_text"] == 1  # not re-fetched — the ledger, not a re-check, prevented it
    finally:
        db.close()


# ── fact_extraction: orphaned-fact pruning (Sources/Facts integrity) ────────────────────

async def test_prune_orphaned_facts_removes_facts_for_deleted_documents(monkeypatch):
    async def fake_list_all_ids():
        return {"doc-still-real"}  # "doc-deleted" is NOT in this set — it was removed from Sources

    monkeypatch.setattr(kb_client, "list_all_document_ids", fake_list_all_ids)

    db = _db()
    try:
        db.add(Fact(fact_id="f-keep", subject_text="a", relationship="b", object_text="c",
                     source_document_id="doc-still-real", confidence_score=0.9, state="linked"))
        db.add(Fact(fact_id="f-orphan", subject_text="a", relationship="b", object_text="c",
                     source_document_id="doc-deleted", confidence_score=0.9, state="linked"))
        db.commit()

        result = await fact_extraction.prune_orphaned_facts(db)
        assert result == {"skipped": False, "removed_count": 1, "removed_fact_ids": ["f-orphan"]}
        assert db.get(Fact, "f-orphan") is None
        assert db.get(Fact, "f-keep") is not None
    finally:
        db.close()


async def test_prune_orphaned_facts_skips_entirely_when_kb_unreachable(monkeypatch):
    async def fake_list_all_ids():
        raise kb_client.KnowledgeBaseUnavailable("connection refused")

    monkeypatch.setattr(kb_client, "list_all_document_ids", fake_list_all_ids)

    db = _db()
    try:
        db.add(Fact(fact_id="f-untouched", subject_text="a", relationship="b", object_text="c",
                     source_document_id="doc-anything", confidence_score=0.9, state="linked"))
        db.commit()

        result = await fact_extraction.prune_orphaned_facts(db)
        assert result["skipped"] is True
        assert result["removed_count"] == 0
        # nothing deleted — an unreachable knowledge-base must never look like "no real documents"
        assert db.get(Fact, "f-untouched") is not None
    finally:
        db.close()


# ── /graph endpoints ──────────────────────────────────────────────────────────────────────

def _seed_structured_graph(db):
    """One project, one meeting tagged to it, two attendees, a decision + action item — enough
    structure to exercise every /graph/* read path in one shared fixture."""
    db.add(Project(project_id="proj1", name="Client Onboarding"))
    db.add(Meeting(meeting_id="m1", title="Kickoff", project_id="proj1"))
    neha = Person(person_id="p-neha", name="Neha", email="neha@example.com")
    harsh = Person(person_id="p-harsh", name="Harsh", email="harsh@example.com")
    db.add_all([neha, harsh])
    db.flush()
    from app.models import meeting_attendee
    db.execute(meeting_attendee.insert().values(meeting_id="m1", person_id="p-neha"))
    db.execute(meeting_attendee.insert().values(meeting_id="m1", person_id="p-harsh"))
    db.add(Decision(decision_id="d1", meeting_id="m1", project_id="proj1", text="6-month trial agreed"))
    db.add(ActionItem(item_id="a1", meeting_id="m1", project_id="proj1", text="Send contract draft", assigned_person_id="p-neha"))
    db.commit()


def test_graph_home_lists_everything():
    db = _db()
    try:
        _seed_structured_graph(db)
        db.add(Fact(subject_text="X", relationship="depends_on", object_text="Y", source_document_id="doc1", confidence_score=0.5, state="review"))
        db.commit()
    finally:
        db.close()

    r = client.get("/graph")
    assert r.status_code == 200
    body = r.json()
    assert {p["person_id"] for p in body["people"]} == {"p-neha", "p-harsh"}
    assert {m["meeting_id"] for m in body["meetings"]} == {"m1"}
    assert {p["project_id"] for p in body["projects"]} == {"proj1"}
    assert len(body["facts"]) == 1

    # display-only counts (PersonSummaryOut) — p-neha attended m1 and was assigned a1,
    # p-harsh attended m1 but was assigned nothing.
    by_id = {p["person_id"]: p for p in body["people"]}
    assert by_id["p-neha"]["meeting_count"] == 1
    assert by_id["p-neha"]["action_item_count"] == 1
    assert by_id["p-harsh"]["meeting_count"] == 1
    assert by_id["p-harsh"]["action_item_count"] == 0

    # display-only attendee count (MeetingSummaryOut) — m1 has both seeded attendees.
    assert body["meetings"][0]["attendee_count"] == 2


def test_graph_home_decorates_facts_with_source_filename(monkeypatch):
    """The exact filename Sources displays (via kb_client.fetch_filenames, the same helper the
    review queue already used) — not a re-derived copy, so Generic Facts can't show a name that
    drifts from what Sources shows for the same document."""
    async def fake_fetch_filenames(ids):
        return {"doc1": "Vendor_Contract.pdf"}

    monkeypatch.setattr(kb_client, "fetch_filenames", fake_fetch_filenames)

    db = _db()
    try:
        db.add(Fact(fact_id="f1", subject_text="s", relationship="r", object_text="o",
                     source_document_id="doc1", confidence_score=0.9, state="linked"))
        db.commit()
    finally:
        db.close()

    body = client.get("/graph").json()
    fact = next(f for f in body["facts"] if f["fact_id"] == "f1")
    assert fact["source_filename"] == "Vendor_Contract.pdf"


def test_graph_project_linked_facts_decorated_with_source_filename(monkeypatch):
    async def fake_fetch_filenames(ids):
        return {"doc1": "Charter.docx"}

    monkeypatch.setattr(kb_client, "fetch_filenames", fake_fetch_filenames)

    db = _db()
    try:
        db.add(Project(project_id="proj-fn", name="Filename Test"))
        db.add(Fact(fact_id="f-fn", subject_text="s", relationship="r", object_text="o",
                     source_document_id="doc1", confidence_score=0.96, state="linked",
                     linked_entity_type="project", linked_entity_id="proj-fn"))
        db.commit()
    finally:
        db.close()

    body = client.get("/graph/project/proj-fn").json()
    assert body["linked_facts"][0]["source_filename"] == "Charter.docx"


def test_graph_person_unknown_404():
    assert client.get("/graph/person/does-not-exist").status_code == 404


def test_graph_person_returns_meetings_co_attendees_decisions_actions():
    db = _db()
    try:
        _seed_structured_graph(db)
    finally:
        db.close()

    r = client.get("/graph/person/p-neha")
    assert r.status_code == 200
    body = r.json()
    assert body["person"]["name"] == "Neha"
    assert {m["meeting_id"] for m in body["meetings"]} == {"m1"}
    assert {p["person_id"] for p in body["co_attendees"]} == {"p-harsh"}
    assert {d["decision_id"] for d in body["decisions"]} == {"d1"}
    assert {a["item_id"] for a in body["action_items"]} == {"a1"}


def test_graph_meeting_unknown_404():
    assert client.get("/graph/meeting/does-not-exist").status_code == 404


def test_graph_meeting_returns_project_attendees_decisions_actions():
    db = _db()
    try:
        _seed_structured_graph(db)
    finally:
        db.close()

    r = client.get("/graph/meeting/m1")
    assert r.status_code == 200
    body = r.json()
    assert body["project"]["project_id"] == "proj1"
    assert {p["person_id"] for p in body["attendees"]} == {"p-neha", "p-harsh"}
    assert len(body["decisions"]) == 1
    assert len(body["action_items"]) == 1


def test_graph_meeting_untagged_project_is_null_not_error():
    db = _db()
    try:
        db.add(Meeting(meeting_id="m-untagged", title="Ad-hoc sync"))
        db.commit()
    finally:
        db.close()

    r = client.get("/graph/meeting/m-untagged")
    assert r.status_code == 200
    assert r.json()["project"] is None


def test_graph_project_unknown_404():
    assert client.get("/graph/project/does-not-exist").status_code == 404


def test_graph_project_merges_direct_and_referenced_meetings_and_includes_linked_facts():
    db = _db()
    try:
        _seed_structured_graph(db)
        # a second meeting NOT directly tagged to proj1, but referenced by a proj1 decision —
        # must still show up in the project's meeting list (the union, not just Meeting.project_id).
        db.add(Meeting(meeting_id="m2", title="Follow-up"))
        db.add(Decision(decision_id="d2", meeting_id="m2", project_id="proj1", text="Approve pricing"))
        db.add(Fact(fact_id="f-linked", subject_text="proj1", relationship="owned_by", object_text="Enterprise Team",
                    source_document_id="doc1", confidence_score=0.96, state="linked",
                    linked_entity_type="project", linked_entity_id="proj1"))
        db.add(Fact(fact_id="f-other", subject_text="Q", relationship="r", object_text="O",
                    source_document_id="doc2", confidence_score=0.9, state="linked",
                    linked_entity_type="meeting", linked_entity_id="m1"))  # different entity type — must NOT show up
        db.commit()
    finally:
        db.close()

    r = client.get("/graph/project/proj1")
    assert r.status_code == 200
    body = r.json()
    assert {m["meeting_id"] for m in body["meetings"]} == {"m1", "m2"}
    assert {d["decision_id"] for d in body["decisions"]} == {"d1", "d2"}
    assert {f["fact_id"] for f in body["linked_facts"]} == {"f-linked"}


def test_graph_facts_review_lists_pending_with_display_fields(monkeypatch):
    async def fake_fetch_filenames(ids):
        return {"doc1": "Vendor_Contract.pdf"}

    monkeypatch.setattr(kb_client, "fetch_filenames", fake_fetch_filenames)

    db = _db()
    try:
        db.add(Project(project_id="proj1", name="Client Onboarding"))
        db.add(Fact(fact_id="f-review", subject_text="the onboarding project", relationship="depends_on",
                    object_text="Company X", source_document_id="doc1", confidence_score=0.62, state="review",
                    linked_entity_type="project", linked_entity_id="proj1"))
        db.add(Fact(fact_id="f-linked-already", subject_text="A", relationship="b", object_text="C",
                    source_document_id="doc1", confidence_score=0.99, state="linked"))
        db.commit()
    finally:
        db.close()

    r = client.get("/graph/facts/review")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1  # only the review-state fact, not the already-linked one
    assert body[0]["fact_id"] == "f-review"
    assert body[0]["source_filename"] == "Vendor_Contract.pdf"
    assert body[0]["guessed_match_name"] == "Client Onboarding"


def test_resolve_fact_confirm_links_it():
    db = _db()
    try:
        db.add(Project(project_id="proj1", name="Client Onboarding"))
        db.add(Fact(fact_id="f1", subject_text="s", relationship="r", object_text="o",
                    source_document_id="doc1", confidence_score=0.62, state="review",
                    linked_entity_type="project", linked_entity_id="proj1"))
        db.commit()
    finally:
        db.close()

    r = client.post("/graph/facts/f1/resolve", json={"confirm": True})
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "linked"
    assert body["linked_entity_id"] == "proj1"


def test_resolve_fact_reject_unlinks_and_clears_guess():
    db = _db()
    try:
        db.add(Fact(fact_id="f2", subject_text="s", relationship="r", object_text="o",
                    source_document_id="doc1", confidence_score=0.5, state="review",
                    linked_entity_type="project", linked_entity_id="proj1"))
        db.commit()
    finally:
        db.close()

    r = client.post("/graph/facts/f2/resolve", json={"confirm": False})
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "unlinked"
    assert body["linked_entity_type"] is None
    assert body["linked_entity_id"] is None


def test_resolve_fact_unknown_404():
    r = client.post("/graph/facts/does-not-exist/resolve", json={"confirm": True})
    assert r.status_code == 404
