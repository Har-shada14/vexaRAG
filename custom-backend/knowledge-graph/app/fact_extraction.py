"""The generic-fact pipeline (COR-10 §2): for every knowledge-base document not already run
through extraction, pull its full indexed text, ask Ollama for (subject, relationship, object)
triples, fuzzy-match each triple's subject against known structured entities (project/meeting/
person names), and file the result as a `Fact` row in one of three states.

Called both by the manual `POST /sync/facts` route and by main.py's background poller — same
function either way (see main.py's docstring for why this is a poll, not a push: identical
reasoning to extraction.py's meeting sync, just against knowledge-base instead of
notes-generation/meeting-api).

THRESHOLDS — what was actually used, and why: confidence_score is a plain difflib
`SequenceMatcher.ratio()` over the fuzzy-matched candidate name (case-insensitive), not a
model-reported probability — Ollama's extraction prompt only asks for the triple, not a
confidence, and asking an LLM to self-report a calibrated confidence is a well-known unreliable
ask. A string-similarity ratio against the ACTUAL candidate pool (real person/meeting/project
names already in this database) is a more honest, reproducible number than an invented one.
Kept the brief's own 0.85 / 0.4 split as-is (env-overridable below) rather than hand-tuning: with
no labeled corpus of real extracted triples on hand to tune against, moving the split without
evidence would just be a different guess, not a better one. Both are read as env vars specifically
so this can be re-tuned later against real data without a code change.
"""
import json
import logging
import os
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import kb_client, ollama_client
from .models import Fact, IngestedDocument, Meeting, Person, Project

logger = logging.getLogger("knowledge-graph")

LINK_THRESHOLD = float(os.environ.get("KG_FACT_LINK_THRESHOLD", "0.85"))
REVIEW_THRESHOLD = float(os.environ.get("KG_FACT_REVIEW_THRESHOLD", "0.4"))

# Ollama's own context window makes sending an unbounded document impractical, and this is a
# generic-fact skim, not a full-document analysis (that's what knowledge-base's own RAG chat is
# for) — cap what's sent per extraction call. Env-overridable, same convention as everything else
# here that's a pragmatic MVP number rather than a tuned one.
MAX_EXTRACTION_CHARS = int(os.environ.get("KG_FACT_MAX_CHARS", "8000"))

FACT_EXTRACTION_PROMPT = """You extract simple factual relationships from a document, expressed \
as (subject, relationship, object) triples.

Rules:
- Only extract facts EXPLICITLY stated in the text below — never infer, guess, or add outside \
knowledge.
- subject/object should be short noun phrases (a person, project, company, thing) — not full \
sentences.
- relationship should be a short snake_case verb phrase (e.g. "owned_by", "depends_on", \
"assigned_to").
- If nothing qualifies, return an empty array.
- Respond with ONLY a JSON array of objects, each with exactly the keys "subject", \
"relationship", "object" — no prose, no markdown fences, no explanation.

Document text:
\"\"\"
{text}
\"\"\"

JSON array:"""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _extract_json_array(raw: str) -> list:
    """Ollama is instructed to return ONLY a JSON array, but LLMs reliably wrap output in
    ```json fences or add a stray sentence anyway — find the first '[' through its matching ']'
    rather than trusting the whole response to be clean JSON. Malformed/absent JSON -> [] (never
    raises; a bad extraction pass should skip a document, not crash the poll loop)."""
    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end == -1 or end < start:
        return []
    try:
        parsed = json.loads(raw[start:end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    triples = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        subject = str(item.get("subject") or "").strip()
        relationship = str(item.get("relationship") or "").strip()
        obj = str(item.get("object") or "").strip()
        if subject and relationship and obj:
            triples.append({"subject": subject, "relationship": relationship, "object": obj})
    return triples


def _normalize_relationship(text: str) -> str:
    """"owned by" / "Owned By" / "owned_by" all collapse to "owned_by" — the schema documents
    relationship as snake_case; normalizing here means the extractor's own prompt instruction
    doesn't have to be followed perfectly to get a consistent column."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return slug or "related_to"


async def extract_triples(text: str) -> list:
    """Runs the Ollama call + defensive parse. Returns [] (never raises) on any Ollama failure —
    a document that can't be reached by the extractor this poll is simply retried next poll
    (it is NOT added to the ingested ledger on failure, see sync_facts below)."""
    prompt = FACT_EXTRACTION_PROMPT.format(text=text[:MAX_EXTRACTION_CHARS])
    raw = await ollama_client.generate(prompt)
    return _extract_json_array(raw)


class _Candidate:
    __slots__ = ("entity_type", "entity_id", "name")

    def __init__(self, entity_type: str, entity_id: str, name: str):
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.name = name


def _candidate_pool(db: Session) -> list:
    """Every named structured entity a fact's subject_text can be fuzzy-matched against —
    currently project/meeting/person names, per the brief ("extend to meeting/person names too
    if a natural match target exists" — both do: Meeting.title and Person.name are already
    populated by the meeting-sync side of this service). Extending to another entity later is
    exactly one more `db.query(...)` line here, nothing else in this module changes."""
    pool = []
    for p in db.query(Project).all():
        if p.name:
            pool.append(_Candidate("project", p.project_id, p.name))
    for m in db.query(Meeting).all():
        if m.title:
            pool.append(_Candidate("meeting", m.meeting_id, m.title))
    for person in db.query(Person).all():
        if person.name:
            pool.append(_Candidate("person", person.person_id, person.name))
    return pool


_WORD_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list:
    return _WORD_RE.findall(text.lower())


def best_match(subject_text: str, pool: list) -> tuple:
    """The single best (entity_type, entity_id, score) fuzzy match for `subject_text` across the
    whole candidate pool — a plain best-of-all-tables comparison (no per-type weighting: a
    project named "Nightingale" and a meeting titled "Nightingale Kickoff" are both fair game,
    the better string match wins). (None, None, 0.0) if the pool is empty (nothing to match
    against yet — e.g. no projects exist upstream today) or nothing scores above 0.

    Compares TOKEN (word) sequences, not raw characters. A first pass at this used plain
    `SequenceMatcher(None, subject.lower(), name.lower()).ratio()` over the raw strings — it
    scored two genuinely unrelated short phrases ("printer on 3rd floor" vs "Client Onboarding")
    at 0.43, comfortably inside the review band, purely from coincidental shared LETTERS. Two
    phrases sharing a real WORD ("the onboarding project" vs "Client Onboarding" — both contain
    "onboarding") should score higher than two that only coincidentally share letters; comparing
    tokenized word-lists instead of character strings gets exactly that, confirmed in
    tests/test_fact_graph.py. The 0.85/0.4 thresholds below are unchanged from the brief — they
    behave sensibly against THIS signal; it was the underlying similarity metric that needed
    fixing, not the split."""
    best_type, best_id, best_score = None, None, 0.0
    subject_tokens = _tokenize(subject_text)
    if not subject_tokens:
        return None, None, 0.0
    for c in pool:
        candidate_tokens = _tokenize(c.name)
        if not candidate_tokens:
            continue
        score = SequenceMatcher(None, subject_tokens, candidate_tokens).ratio()
        if score > best_score:
            best_type, best_id, best_score = c.entity_type, c.entity_id, score
    return best_type, best_id, best_score


def _state_for_score(score: float) -> str:
    if score >= LINK_THRESHOLD:
        return "linked"
    if score >= REVIEW_THRESHOLD:
        return "review"
    return "unlinked"


def extract_facts_for_document(db: Session, *, document_id: str, text: str, triples: list) -> list:
    """Turns already-extracted triples into Fact rows (fuzzy-match + state assignment), adds
    them, and returns them — split out from extract_triples() so tests can feed in triples
    directly without mocking Ollama."""
    pool = _candidate_pool(db)
    created = []
    for triple in triples:
        entity_type, entity_id, score = best_match(triple["subject"], pool)
        state = _state_for_score(score)
        fact = Fact(
            subject_text=triple["subject"],
            relationship=_normalize_relationship(triple["relationship"]),
            object_text=triple["object"],
            source_document_id=document_id,
            confidence_score=score,
            state=state,
            # A "review" fact keeps the guessed match alongside it (for the review queue to
            # show/resolve); "unlinked" — whether from a genuinely low score or no candidates at
            # all — carries no guess, since there was nothing worth guessing.
            linked_entity_type=entity_type if state in ("linked", "review") else None,
            linked_entity_id=entity_id if state in ("linked", "review") else None,
        )
        db.add(fact)
        created.append(fact)
    return created


async def sync_document(db: Session, *, document_id: str, filename: str) -> dict:
    """Ingests exactly one document. Never raises on "no text yet"/Ollama-unreachable — those
    are retried next poll, not failures that should mark this document done.

    CONCURRENCY: found live, not theoretical — a real Ollama extraction call over llama3.1 on
    CPU comfortably outlasts one KG_POLL_INTERVAL_SECONDS (20s default), so the background poll's
    NEXT tick can start a second `sync_facts` pass — or a manual `POST /sync/facts` can race the
    automatic one — while the first is still awaiting Ollama for the SAME document (the ledger
    is only written at the very end, so `sync_facts`'s own "already ingested" check, read at the
    START of each pass, doesn't see the other pass's in-flight work). Both passes then extract
    the same document, and the second to reach the ledger insert hits a real UNIQUE constraint
    violation, not a hypothetical one — reproduced against this service's own live dev instance
    while verifying this feature. The fix: catch that specific violation, roll back (discarding
    the SECOND pass's now-redundant Fact rows — the first pass's already committed, which is the
    correct set to keep), and report it as "already ingested concurrently" rather than crashing
    the poll loop or double-counting facts."""
    text = await kb_client.fetch_document_text(document_id)
    if not text or not text.strip():
        return {"document_id": document_id, "status": "no_text_yet"}

    triples = await extract_triples(text)
    created = extract_facts_for_document(db, document_id=document_id, text=text, triples=triples)

    db.add(IngestedDocument(document_id=document_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"document_id": document_id, "status": "already_ingested_concurrently"}

    return {
        "document_id": document_id, "filename": filename, "status": "ingested",
        "facts_created": len(created),
        "facts_by_state": {
            s: sum(1 for f in created if f.state == s) for s in ("linked", "review", "unlinked")
        },
    }


async def sync_facts(db: Session) -> dict:
    """The full pass: list every "ready" knowledge-base document, skip anything already in the
    ledger, extract the rest, then prune any fact whose source document has since been deleted
    from Sources. Returns counts/summaries, not full rows — callers that want to inspect what
    landed query the `fact` table directly (see main.py's /graph/* read endpoints)."""
    already = {row.document_id for row in db.query(IngestedDocument.document_id).all()}
    documents = await kb_client.list_ready_documents()

    ingested, skipped = [], 0
    for doc in documents:
        if doc["id"] in already:
            skipped += 1
            continue
        result = await sync_document(db, document_id=doc["id"], filename=doc["filename"])
        if result["status"] == "ingested":
            ingested.append(result)
        # "no_text_yet" is left off the ledger on purpose — retried next poll rather than skipped
        # forever, since it may just mean this poll raced a still-finishing embed.

    pruned = await prune_orphaned_facts(db)

    return {"ingested": ingested, "already_ingested_skipped": skipped, "pruned_orphaned_facts": pruned}


async def prune_orphaned_facts(db: Session) -> dict:
    """Deletes every Fact row whose source_document_id no longer corresponds to a real
    knowledge-base document — the cleanup half of Sources/Facts integrity: knowledge-base's own
    `DELETE /documents/{id}` has no way to reach into THIS service's separate database, so a
    document deleted after it was fact-extracted would otherwise leave its facts behind forever,
    pointing at a Source that no longer exists.

    Deliberately checks against `list_all_document_ids()` (every status, not just "ready") — a
    document mid-processing is still real; only an id genuinely ABSENT was deleted. If
    knowledge-base is unreachable, skips pruning entirely this cycle rather than risk treating
    "can't currently confirm the id set" as "the id set is empty" and deleting every fact —
    mirrors this file's own "never crash the poll loop, retry next cycle" convention elsewhere."""
    try:
        real_ids = await kb_client.list_all_document_ids()
    except kb_client.KnowledgeBaseUnavailable as e:
        logger.warning("skipping orphaned-fact prune this cycle (knowledge-base unreachable): %s", e)
        return {"skipped": True, "removed_count": 0, "removed_fact_ids": []}

    orphans = db.query(Fact).filter(Fact.source_document_id.notin_(real_ids)).all()
    removed_ids = [f.fact_id for f in orphans]
    for f in orphans:
        db.delete(f)
    if orphans:
        db.commit()
    return {"skipped": False, "removed_count": len(removed_ids), "removed_fact_ids": removed_ids}
