# projects

The project data model and scoping logic: what a "project" is in the custom product, who
belongs to it, and how every other custom-backend service (notes-generation, knowledge-base,
identity-resolution) scopes its data to one.

Built out first: **per-meeting Allow/Deny consent** — the enforcement gate every downstream
custom-backend service must check before acting on a meeting's transcript. Vexa itself has no
such prompt (only an auto-join toggle), so this is the missing piece the rest of the product's
data-processing features are gated behind.

## Run

```bash
cd custom-backend/projects
docker compose up -d          # starts Postgres on localhost:5459 (own container/volume)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9102
# then: curl http://localhost:9102/health
```

`PROJECTS_DATABASE_URL` overrides the default local connection string
(`postgresql+psycopg://vexa_custom:vexa_custom@localhost:5459/projects`).

## Endpoints

- `GET /consent/{meeting_id}` — `{ meeting_id, status: "needed"|"granted"|"denied", user_id?, decided_at? }`.
  No row yet → `"needed"`.
- `POST /consent/{meeting_id}` — body `{ user_id, decision: "allow"|"deny" }` (upsert). Called by
  the terminal's `/api/consent/{meetingId}` route, which resolves `user_id` server-side from the
  logged-in user's session — never trust a client-supplied user id here directly if this
  endpoint is ever exposed to another caller.
- `GET /consent/{meeting_id}/gate` — **the enforcement gate.** `200 {allowed: true}` if the
  latest decision is `"allow"`; `403` (with the current status in the body) otherwise. Every
  service that acts on a meeting's data (notes-generation, email-sender) calls this first.

## Terminal integration

`vexa/clients/terminal`'s `MeetingTab` header shows a `ConsentChip` (`src/surfaces/consent.tsx`)
next to the bot controls — reads/writes through `src/app/api/consent/[meetingId]/route.ts`,
which forwards to this service at `PROJECTS_SERVICE_URL` (default `http://127.0.0.1:9102`). Set
that env var in the terminal's local env before running it against this service.

## Status

Consent: real (Postgres-backed, both endpoints + the gate). Project/membership data model +
scoping dependency: **not built yet** — still scaffold for that part.

## Next (build one at a time)

1. Project + membership models, own tables in the same DB.
2. `POST /projects`, `GET /projects`, `POST /projects/{id}/members`.
3. A scoping dependency other services import (or call over HTTP) to answer
   "does user X have access to project Y" — this is the authorization seam every
   other custom-backend service will need.
