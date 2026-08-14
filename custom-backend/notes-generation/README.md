# notes-generation

Generates meeting notes/summaries from an already-completed meeting's transcript, using a local
Ollama model instead of Vexa's own Anthropic-credential-gated copilot.

**Why this exists as a separate service** (from live testing against Vexa 0.12): Vexa's own notes
pipeline requires an `ANTHROPIC_API_KEY`/`CLAUDE_CODE_OAUTH_TOKEN` credential, and even with one
configured, it only arms correctly while a meeting is still live (a Redis-stream timing race —
arming after the last transcript segment already arrived means the writer never triggers).
Calendar-triggered auto-join never arms it at all. This service sidesteps both problems: it runs
on-demand or automatically off Vexa's **existing, reliable** webhook mechanism, against a
transcript that's already fully saved.

## The trigger — why a webhook, not a raw Redis listener

Vexa already emits a `session_end` message on a per-meeting Redis stream (`tc:meeting:{id}`), but
that's the FRAGILE bot-emitted signal (never fires if the bot is killed, or stopped while still in
a waiting room). meeting-api also fires a `webhook.v1` **`meeting.completed`** event through its
own retrying, HMAC-signed delivery mechanism, from the exact same lifecycle-callback code path
that receives every bot's terminal status — auto-joined or manually dispatched, no difference.
That's the reliable signal, and Vexa already built delivery/retry/signature-verification around
it. Building a Redis stream consumer here would mean re-implementing that (discovering new
per-meeting stream keys, retry/backoff, no delivery ledger) for strictly worse reliability than
just receiving the webhook Vexa already sends. So: **`POST /webhooks/meeting-completed` in this
service, registered as the account's webhook_url** — zero changes inside `vexa/core` required.

## Register the webhook (one-time, per Vexa account)

```bash
curl -X PUT http://localhost:18057/user/webhook \
  -H "Authorization: Bearer <your VEXA_API_KEY>" -H "Content-Type: application/json" \
  -d '{"webhook_url": "http://host.docker.internal:9104/webhooks/meeting-completed", "webhook_secret": "<a-shared-secret>"}'
```
Set the same secret as `WEBHOOK_SECRET` in this service's env — the signature is verified before
anything else runs. `meeting.completed` is default-enabled, so no `webhook_events` override needed.

## Known Issue: Webhook Registration 403s (RESOLVED 2026-08-12)

**Symptom:** `scripts/Start-NotesTunnel.ps1` / `Test-NotesTunnel.ps1` fails to register the webhook
with a `403 Forbidden` from `PUT /user/webhook`, sometimes repeatedly over days — requiring a
freshly-generated API token each time to get it working again.

**Root cause:** the script's `$Script:ApiToken` (in `scripts/_TunnelCommon.ps1`) was a *copied
terminal-login session token* — i.e. one minted with the literal `name = "terminal-login"`. Vexa's
terminal automatically prunes old tokens with that exact name to keep the per-user token list
bounded (cap of `VEXA_TERMINAL_LOGIN_TOKEN_CAP`, default 3 — see
`clients/terminal/src/app/api/auth/adminApi.ts`, `pruneLoginTokens()`): every sign-in mints a new
`terminal-login` token and deletes the oldest ones beyond the cap. The script's copied-out token
kept getting silently deleted by that process as later sign-ins happened elsewhere, so the next
registration attempt hit admin-api's `get_current_user` dependency
(`core/identity/services/admin-api/src/admin_api/app/main.py:60-73`), which returns a bare `403`
whenever the token string has no matching row in `api_tokens` — no expiry, no distinct error, just
403. This was confirmed directly against admin-api's logs: 408 `403 Forbidden` responses on
`/user/webhook` recorded between 2026-08-03 and the last one at **2026-08-12 06:10:55 UTC**, then
zero 403s in the 24+ hours since the fix (153 consecutive `200 OK`s as of this writing).

**The fix:** mint a dedicated, purpose-named token instead of copying a terminal-login token —
via **Settings → API Tokens** in the terminal UI, or `POST /admin/users/{user_id}/tokens` with a
custom `name` — and leave the expiry as **"never expires"**. A token with any name other than
exactly `"terminal-login"` is permanently excluded from the prune. Concretely: the script now
points at `api_tokens` row **id=19**, renamed from blank to `"webhook-script"` (a metadata-only
rename — no new token was minted, the secret value in `_TunnelCommon.ps1` did not change).

**How to verify it's fixed:** open Settings → API Tokens and check the token's displayed name —
if it does **not** read exactly `terminal-login`, it is safe from this pruning mechanism.

**Note:** `api_tokens` row **id=18** (an unused, blank-named duplicate minted during this same
troubleshooting session) is currently orphaned — safe to ignore, or delete via Settings → API
Tokens if you want to tidy it up.

**Separately flagged, not yet fixed:** `get_current_user`
(`core/identity/services/admin-api/src/admin_api/app/main.py:60-73`) does not check `expires_at`
the way the gateway's `/internal/validate` path does, and conflates "token not found" with "wrong
scope" under the same undifferentiated 403. Worth a real fix upstream later; out of scope for this
specific issue since a non-expiring, correctly-named token sidesteps it entirely.

## Run

```bash
cd custom-backend/notes-generation
docker compose up -d          # starts Postgres on localhost:5460 (own container/volume)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9104
```

Requires Ollama running locally (`ollama serve`, default `http://localhost:11434`; pull the model
first: `ollama pull llama3.1`).

## Config (env vars)

| Var | Default | What |
|---|---|---|
| `NOTES_DATABASE_URL` | `postgresql+psycopg://vexa_custom:vexa_custom@localhost:5460/notes` | this service's own store |
| `OLLAMA_URL` | `http://localhost:11434` | local Ollama HTTP API |
| `OLLAMA_MODEL` | `llama3.1` | model name — never hardcoded elsewhere |
| `MEETING_API_URL` | `http://127.0.0.1:18080` | Vexa's meeting-api, for `GET /transcripts/{platform}/{native}` |
| `PROJECTS_SERVICE_URL` | `http://127.0.0.1:9102` | the consent gate this service checks before acting |
| `EMAIL_SENDER_URL` | `http://127.0.0.1:9105` | chained after a successful auto-generation |
| `WEBHOOK_SECRET` | unset | verifies `X-Webhook-Signature` on the completion webhook; unset = unverified (dev only) |

## Endpoints

- `POST /generate/{native_meeting_id}` — body `{platform, user_id}`. Checks consent (403 if not
  granted), fetches the transcript from meeting-api, calls Ollama, stores + returns the notes.
  `user_id` is required because meeting-api's transcript endpoint needs it (this service has no
  independent identity to resolve it from).
- `GET /notes/{native_meeting_id}` — previously generated notes, or 404.
- `POST /webhooks/meeting-completed` — the automatic trigger (see above). Runs the SAME
  generation path as `/generate`, then best-effort triggers `email-sender`'s `/send`.

## Status

Real: transcript fetch, Ollama call (structured summary/decisions/action-items with owner where
identifiable), Postgres storage, retrieval, the completion webhook, consent gate.

## Next

- Alembic migrations (deferred — `Base.metadata.create_all` is the MVP, same as `projects`).
- A `PATCH /notes/{id}` for a human edit pass before it's emailed out.
