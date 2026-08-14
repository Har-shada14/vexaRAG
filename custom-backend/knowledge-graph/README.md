# knowledge-graph

The hybrid knowledge graph (COR-10): structured tables (person/meeting/project/decision/
action_item) extracted from notes-generation's already-produced meeting output, PLUS a generic
`fact` table for anything a document says that doesn't fit those tables — extracted by Ollama
from knowledge-base's already-indexed document text, fuzzy-matched against the structured
entities. One unified, click-through `/graph/*` query surface sits over both halves. This
service generates nothing on its own initiative and touches no other service's code or
database — only already-public read endpoints (notes-generation's `GET /notes/{id}`,
meeting-api's transcript/meetings endpoints, knowledge-base's `GET /documents` +
`GET /documents/{id}/chunks`).

## Status

Built: automatic background sync for BOTH halves (meeting-derived structured facts AND
document-derived generic facts), manual triggers (`POST /sync`, `POST /sync/facts`), the full
`/graph/*` query surface (home / person / meeting / project / facts review / resolve), plus the
original three read endpoints (`GET /people/{id}/action-items`, `GET /projects/{id}/decisions`,
`GET /meetings/{id}`). Tested (`tests/test_knowledge_graph.py`,
`tests/test_fact_graph.py` — 38 cases) against sqlite; the structured half is additionally
verified end-to-end against real completed meetings + a live instance (see prior status notes).

## Run

```bash
cd custom-backend/knowledge-graph
docker compose up -d          # starts Postgres on localhost:5463 (own container/volume)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9108
```

## Config (env vars)

| Var | Default | What |
|---|---|---|
| `KG_DATABASE_URL` | `postgresql+psycopg://vexa_custom:vexa_custom@localhost:5463/knowledge_graph` | this service's own store |
| `MEETING_API_URL` | `http://127.0.0.1:18080` | Vexa's meeting-api, for completed-meeting listing + attendees |
| `NOTES_SERVICE_URL` | `http://127.0.0.1:9104` | notes-generation, for `GET /notes/{id}` (read-only, never modified) |
| `KNOWLEDGE_BASE_SERVICE_URL` | `http://127.0.0.1:9107` | knowledge-base, for `GET /documents` + `GET /documents/{id}/chunks` (read-only) |
| `OLLAMA_URL` | `http://localhost:11434` | same Ollama instance knowledge-base's own chat/embedding already use |
| `OLLAMA_MODEL` | `llama3.1` | model used for fact extraction |
| `KG_SYNC_USER_ID` | `1` | `x-user-id` sent to meeting-api by the background sync (no real per-request caller for a background job) |
| `KG_POLL_INTERVAL_SECONDS` | `20` | how often BOTH background syncs run (meeting-derived + document-derived) |
| `KG_FACT_LINK_THRESHOLD` | `0.85` | fuzzy-match score >= this → `state="linked"` |
| `KG_FACT_REVIEW_THRESHOLD` | `0.4` | score >= this (but below link) → `state="review"`; below this → `state="unlinked"` |
| `KG_FACT_MAX_CHARS` | `8000` | characters of document text sent to Ollama per extraction call |

## The fact pipeline — extraction, matching, thresholds

`fact_extraction.py`, triggered the same way as the meeting sync (see "Why polling" below, same
reasoning against knowledge-base instead of notes-generation/meeting-api):

1. Poll knowledge-base's `GET /documents` for `status="ready"` documents not already in the
   `ingested_document` ledger.
2. Pull the document's full indexed text via the new `GET /documents/{id}/chunks` (added to
   knowledge-base specifically for this — the raw uploaded file is deleted once embedded, so the
   vector store's own chunks are the only place the text still lives; this did NOT touch
   knowledge-base's upload/processing code, only added a read endpoint over already-produced data).
3. Ask Ollama for `(subject, relationship, object)` triples (prompted to extract only what's
   explicitly stated — never inferred).
4. Fuzzy-match each triple's `subject_text` against every named Project/Meeting/Person already
   in this database (word-TOKEN `SequenceMatcher` ratio, not raw character ratio — see
   `fact_extraction.py::best_match`'s own docstring for why: a first pass using character-level
   `SequenceMatcher` scored two genuinely unrelated phrases at 0.43 purely from coincidental
   shared letters, which would have flooded the review queue with noise. Comparing tokenized
   words instead means only a real shared WORD moves the score, confirmed in
   `tests/test_fact_graph.py`).
5. File the result: `>= 0.85` → `state="linked"` (auto); `0.4–0.85` → `state="review"` (queued,
   guessed match stored alongside); `< 0.4` → `state="unlinked"` (no guess stored). **Both
   thresholds are the brief's own starting numbers, kept as-is** — with no labeled corpus of real
   extracted triples on hand to tune against, moving the split without evidence would just be a
   different guess, not a better one; both are env vars specifically so they can be revisited
   against real data later without a code change.

## Why polling, not a webhook — the trigger architecture

notes-generation's own automatic trigger is Vexa's `meeting.completed` webhook. That registration
(admin-api's `PUT /user/webhook`) holds exactly **one** URL per account — notes-generation already
occupies it. This service could only also receive that push by either modifying notes-generation
to relay it onward (against this project's own rule: notes-generation is not to be touched), or by
re-registering the single webhook URL away from notes-generation to point here instead (which
would silently break notes-generation's own trigger — the thing this project explicitly doesn't
want disturbed).

So instead, this service polls — mirroring a pattern that already exists in this codebase:
knowledge-base's own `sync_meetings` (list completed meetings from meeting-api, fetch
notes-generation's output per meeting, skip what's already processed). One improvement over that
precedent: an explicit `ingested_meeting` ledger table, rather than inferring "already done" from
whether any fact row exists — a meeting with genuinely *empty* decisions/action_items would
otherwise never satisfy that check and get re-fetched from notes-generation on every single poll,
forever.

Net effect: automatic, zero-manual-action ingestion, with a latency window of one poll interval
(default 20s) instead of an instant push — and notes-generation keeps working exactly as it did
before this service existed.

## Schema

- `person(person_id, name, email)` — deduplicated by `email` (unique), the only stable identifier
  meeting-api's attendee data carries.
- `meeting(meeting_id, title, date, platform, project_id)` — `meeting_id` = the native_meeting_id,
  matching notes-generation's own `MeetingNote.meeting_id` exactly, no translation needed.
  `project_id` nullable — project tagging isn't wired up anywhere upstream yet.
- `project(project_id, name)` — exists ready; nothing creates rows here today.
- `meeting_attendee(meeting_id, person_id)` — the person↔meeting "attended" junction.
- `decision(decision_id, meeting_id, project_id, text, source_type)`
- `action_item(item_id, meeting_id, project_id, text, assigned_person_id, due_date, source_type)`
- `ingested_meeting(meeting_id, ingested_at)` — the meeting-sync ledger (see above).
- `fact(fact_id, subject_text, relationship, object_text, source_document_id, confidence_score,
  state, linked_entity_type, linked_entity_id, created_at)` — the generic-fact table (see "The
  fact pipeline" above). `source_document_id` references knowledge-base's OWN `documents.id` — a
  different service/database — so it's a plain string, not a foreign key, same
  cross-service-reference convention as `Meeting.meeting_id` referencing notes-generation's
  `MeetingNote.meeting_id`.
- `ingested_document(document_id, ingested_at)` — the fact-extraction sync ledger, same shape
  and same reason as `ingested_meeting`.

**`source_type`** (on `decision`/`action_item`) is a plain string, not a DB enum — adding a new
Postgres ENUM value is a real migration; adding a new recognized string is not. Only `"meeting"`
is populated today. Reserved (not built, no ingestion, no reference columns yet):
`teams_chat, git_repo, video, database, code, web_search, image, audio`. **`meeting_id` is
nullable** on both tables specifically because it is itself a source-specific reference column in
the same sense a future `chat_message_id`/`repo_commit_id` would be — a decision from a
non-meeting source wouldn't have one. When any of those sources actually gets built, it adds its
own nullable reference column at that point; none exist preemptively today, since none of those
sources exist either.

**`ActionItem.assigned_person_id`** is only populated when notes-generation's free-text `owner`
string (an LLM's own extraction from the transcript — not an email, not guaranteed to match a
real attendee's name character-for-character) can actually be matched against one of that
meeting's real attendees (exact case-insensitive match, then a substring fallback — see
`extraction.py::_match_owner`). No match leaves it null rather than guessing.

## Endpoints

- `GET /health`
- `POST /sync` — manual full meeting-sync pass (same logic the background poller runs automatically).
- `POST /sync/facts` — manual full fact-extraction pass (ditto, for the document/Ollama half).
- `GET /people` — every known person.
- `GET /people/{person_id}/action-items` — "what has person X been assigned across all
  meetings," joined with meeting for context.
- `GET /projects/{project_id}/decisions` — "what decisions came from project Y," joined through
  meeting. Returns real rows once project tagging exists upstream; no code change needed then.
- `GET /meetings/{meeting_id}` — one meeting's full extracted graph (attendees + decisions +
  action items).

### `/graph/*` — the click-through query surface the terminal's Graph tab is built against

- `GET /graph` — "Graph home": every person/meeting/project + every generic fact of every state.
- `GET /graph/person/{id}` — attended meetings, co-attendees (share >= 1 meeting), decisions
  from those meetings, assigned action items. 404 for an unknown person.
- `GET /graph/meeting/{id}` — project (null if untagged), attendees, decisions, action items.
  404 for an unknown meeting.
- `GET /graph/project/{id}` — meetings (union of directly-tagged AND meetings referenced by one
  of the project's own decisions/action_items — the two are independent nullable columns, so
  either can carry the tag alone), decisions, action items, and `state="linked"` facts pointing
  here. 404 for an unknown project (real rows only once something tags a project — see Status).
- `GET /graph/facts/review` — every `state="review"` fact, decorated with a display-only source
  filename + guessed-match name (both resolved at query time, never stored on `Fact`).
- `POST /graph/facts/{id}/resolve` `{"confirm": true|false}` — confirmed → `state="linked"`
  (keeps the stored guess); rejected → `state="unlinked"` (clears it). 404 for an unknown fact.

## Boundary honored

This folder was created/touched, plus ONE minimal addition elsewhere: knowledge-base gained a
new read-only `GET /documents/{id}/chunks` endpoint (returns a document's already-indexed text,
concatenated) — added because the raw uploaded file is deleted once embedded, so there was no
existing public endpoint this service could read a document's full text from (unlike
notes-generation's pre-existing `GET /notes/{id}`, which needed no such addition). That one new
route does not touch knowledge-base's upload/processing code at all — same "new read endpoint
over already-produced data" pattern this service already used for itself. Every other
cross-service call here (meeting-api, notes-generation, the rest of knowledge-base) is a
read-only HTTP call into an already-public, unmodified endpoint.

## Next

- Alembic migrations (deferred — `Base.metadata.create_all` is the MVP, same as every other
  custom-backend service).
- Project tagging upstream (meeting-api or a dedicated mechanism), so `meeting.project_id` /
  `GET /projects/{id}/decisions` / `GET /graph/project/{id}` start carrying real rows — today
  `Project` has no creation path at all (by design: nothing upstream tags anything with a
  project yet), so `GET /graph/project/{id}` 404s for every id until one is created directly.
- Fuzzy-matching's own next step, if real usage shows it's warranted: extending
  `fact_extraction.py::_candidate_pool` to weight matches (e.g. prefer a longer/more specific
  candidate name over a shorter coincidental one) — not done here for lack of real extracted-fact
  data to justify the extra complexity against.
- Whichever of `teams_chat, git_repo, video, database, code, web_search, image, audio` gets built
  first: add its own nullable reference column to `decision`/`action_item` at that point, plus an
  ingestion path that writes `source_type` accordingly — the query endpoints need no changes.
