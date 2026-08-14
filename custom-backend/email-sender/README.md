# email-sender

Sends generated meeting notes/summaries to a meeting's attendees, via Gmail API (personal/
Workspace Google accounts) or plain SMTP (a single generic mailbox) depending on the meeting's
platform (`google_meet` → Gmail, `teams` → SMTP — override with `EMAIL_PROVIDER_DEFAULT` if that
signal isn't reliable for your accounts).

**Why this exists as a separate service**: Vexa has no outbound email capability anywhere in its
codebase — confirmed by direct search. Attendee emails ARE captured by Vexa's calendar sync
(`meeting.data.attendees`) but nothing downstream sends anything to them.

**Graph → SMTP migration note**: the Teams/organizer path used to be Microsoft Graph API
(`/me/sendMail`, per-user OAuth). It's now plain SMTP through one generic mailbox — a per-user
OAuth consent for a single internal mailbox added real operational fragility (a one-time browser
login, a refresh token that can be silently revoked) for no benefit a generic mailbox's app
password doesn't already cover. `app/graph_client.py` is kept, UNUSED for email, as a reference/
starting point for a real future need — Teams chat ingestion will need its own Graph OAuth
(different scopes, different endpoints) — see its own docstring.

## Run

```bash
cd custom-backend/email-sender
docker compose up -d          # starts Postgres on localhost:5461 (own container/volume)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9105
```

## What I need from you before a real send can be tested

Nothing below is required to run this service — it starts, stores state, and reports
`skipped_not_configured` cleanly until you provide credentials. To actually send:

**Gmail (personal account):**
1. Google Cloud Console → a project → "APIs & Services" → enable the **Gmail API**.
2. Create an OAuth **Desktop app** (or Web app) credential → gives you a **Client ID** and
   **Client Secret**.
3. Under "OAuth consent screen", add your own Gmail address as a **test user** (personal-account
   apps stay in "Testing" mode indefinitely for a single user — no Google review needed).
4. Set `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` in this service's `.env` (loaded automatically
   at startup via `python-dotenv` — **never paste these into chat**).
5. Open `http://localhost:9105/oauth/gmail/start` in your own browser, sign in, approve — you land
   back on `/oauth/gmail/callback`, which exchanges the code and stores the refresh token in this
   service's own Postgres. The token itself never appears in any API response, log, or to me.
6. `GET /oauth/status` will now show `"gmail_configured": true`.

**SMTP (Teams organizer) — the fully-built path (retry/classification/status/notify):**
1. Create a generic mailbox (not a personal or company account) with whatever provider you like
   (Gmail, Outlook.com, Zoho, a hosting provider's mailbox, ...).
2. Turn on 2-step verification for it, then generate an **app password** scoped to
   "Mail"/"SMTP" — never use the real account password.
3. Set these in this service's `.env` (loaded automatically at startup via `python-dotenv` —
   **never paste these into chat**):
   ```
   SMTP_HOST=smtp.gmail.com          # or smtp-mail.outlook.com, smtp.zoho.com, your relay's host
   SMTP_PORT=587                     # 587 = STARTTLS (default); 465 = implicit TLS
   SMTP_USERNAME=your-generic-mailbox@example.com
   SMTP_PASSWORD=the-app-password-not-the-real-password
   SMTP_FROM_ADDRESS=your-generic-mailbox@example.com
   ADMIN_NOTIFY_EMAIL=<mailbox to receive failure alerts>
   ```
4. That's it — no browser consent step, no refresh token. `GET /oauth/status` will show
   `"smtp_configured": true` the moment these are all set (it's a plain env-var check, not a
   stored credential).

Format: **environment variables on the machine/container running this service** — I will never
ask you to paste a password into this conversation.

**A limitation worth knowing before testing failure modes:** most SMTP servers don't synchronously
validate deliverability either — a syntactically-valid-but-nonexistent mailbox is often accepted
and only bounces later via NDR, invisible to this API. This service validates email syntax itself
before ever opening an SMTP connection (`smtp_client.is_syntactically_valid_email`), so the one
*reliably reproducible* bad-recipient failure is a malformed address (e.g. `not-an-email`) — not
a well-formed-but-fake one. A real nonexistent-mailbox rejection, if your provider does reject it
synchronously (many do, at `RCPT TO`), surfaces as `smtplib.SMTPRecipientsRefused` →
`failed_bad_recipient`, same classification either way.

## Config (env vars)

| Var | Default | What |
|---|---|---|
| `EMAIL_DATABASE_URL` | `postgresql+psycopg://vexa_custom:vexa_custom@localhost:5464/email` | this service's own store (port 5464, not 5461 — see docker-compose.yml) |
| `PROJECTS_SERVICE_URL` | `http://127.0.0.1:9102` | the consent gate checked before every send |
| `NOTES_SERVICE_URL` | `http://127.0.0.1:9104` | fetches (or triggers) the notes to send |
| `MEETING_API_URL` | `http://127.0.0.1:18080` | fetches attendee emails + meeting title/date from `meeting.data` |
| `EMAIL_PROVIDER_DEFAULT` | `gmail` | fallback when the platform doesn't map to a known provider |
| `EMAIL_MAX_TRANSIENT_RETRIES` | `3` | rounds of retry for a transient SMTP failure, per recipient |
| `EMAIL_RETRY_BACKOFF_SECONDS` | `2,5,10` | backoff between retry rounds (comma-separated seconds) |
| `ADMIN_NOTIFY_EMAIL` | unset | receives a failure-notification email (via SMTP) on any non-`sent` recipient outcome |
| `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` / `GMAIL_REDIRECT_URI` | unset | Gmail OAuth app |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_FROM_ADDRESS` | unset / `587` | the generic mailbox — see setup above |
| `MS_CLIENT_ID` / `MS_CLIENT_SECRET` / `MS_TENANT_ID` / `MS_REDIRECT_URI` | unset | **unused for email** — kept only in case the same Azure AD app is reused for a future Teams-chat-ingestion feature; see `app/graph_client.py` |

All of the above are read from a `.env` file in this folder at startup (`python-dotenv`), or from
the real process environment — either works.

## Endpoints

- `POST /send/{native_meeting_id}` — body `{platform, user_id}`. Checks consent (403 if not
  granted, and logs a `skipped_consent_denied` row so the meeting page can say why). For `teams`
  (SMTP): fetches attendees + the meeting's title/date from meeting-api, builds the subject
  ("Meeting notes: `<title>` — `<date>`"), gets-or-generates notes, then sends **individually to
  each recipient** over one SMTP connection opened once and reused (mirrors the old Graph
  behavior's per-recipient isolation, so one bad address still can't block everyone). Each
  recipient's outcome is classified `sent` / `failed_bad_recipient` (skipped, no retry) /
  `failed_auth` (permanent, no retry, short-circuits the rest of that send since bad mailbox
  credentials can't work for anyone) / `failed_transient` (retried up to
  `EMAIL_MAX_TRANSIENT_RETRIES` times with backoff before giving up). Any non-`sent` outcome
  triggers `ADMIN_NOTIFY_EMAIL` (best-effort, falls back to a `CRITICAL` log line if the notify
  send itself can't go out). For `google_meet` (Gmail): unchanged single-batch send, no
  retry/classification — untouched by the SMTP migration.
- `POST /send/{native_meeting_id}/retry` — body `{email?}` (both optional). With no body, retries
  every recipient from the last attempt that isn't `sent` yet; with `email`, retries only that one
  address. Recovers `platform`/`user_id` from the last logged `SendLog` row, so the caller never
  needs to resupply them. SMTP-only (Gmail has no per-recipient retry to scope to).
- `GET /status/{native_meeting_id}` — the meeting page's one-call status: `overall_status`
  (`not_sent` / `sent` / `partially_sent` / `failed` / `skipped_consent_denied`), `sent_count` /
  `total_recipients`, per-recipient detail, and `can_retry`.
- `GET /sends/{native_meeting_id}` — the batch-level send-log history for a meeting.
- `GET /oauth/status` — `gmail_configured` (stored refresh token, never the token itself) and
  `smtp_configured` (a plain env-var check — SMTP has no per-user consent step or stored credential).
- `GET /oauth/gmail/start` / `GET /oauth/gmail/callback` — Gmail's one-time consent flow, unchanged.
  (There is no `/oauth/graph/*` anymore — removed with the Graph → SMTP migration.)

## Automatic trigger

Already wired from the **notes-generation** side (`app/main.py`'s `_trigger_email_send`), not
here: once notes-generation finishes generating notes for a completed meeting (itself triggered by
Vexa's `meeting.completed` webhook), it POSTs to this service's `POST /send/{id}` as a best-effort
call. No changes were needed in notes-generation for this — the trigger already existed, and
nothing about it changed with the Graph → SMTP migration (it just calls `POST /send/{id}`, unaware
of which provider handles it).

## Admin failure notification

Reuses the same SMTP send path that's already working for real mail (`smtp_client.send_one`),
addressed to `ADMIN_NOTIFY_EMAIL` — not a separate channel to configure or that could itself be
broken independently. If the failure that triggered it WAS an SMTP auth error (bad mailbox
credentials), the notification attempt will hit the same broken login and fail too; that case is
caught and falls back to a `CRITICAL`-level log line (`email-sender.notify` logger) instead of
raising, since a notification about a failure must never itself become a second, louder failure.

## UI

A small widget was added to `vexa/clients/terminal`'s existing generated-notes page
(`src/surfaces/notesView.tsx`, `EmailStatusWidget`), fed by a new proxy route
(`src/app/api/email-status/[meetingId]/route.ts` → `GET /status` / `POST /send/.../retry`, via a
new `EMAIL_SENDER_SERVICE_URL` env var). Shows nothing until a send has been attempted; then either
"Notes emailed to attendees ✓ Sent to N attendees · `<timestamp>`" or "Email failed to send" with a
per-recipient Retry button and a "Retry all failed" button.

## Status

Real, tested (`tests/test_email_sender.py`, 22 tests): attendee + meeting title/date fetch,
consent gate (with skip-logging), notes fetch/trigger, both providers' OAuth
structure, Gmail's original single-batch send, and Graph's full per-recipient
send/retry/classification/status/notify pipeline. Exercised against mocked Graph responses;
real-credential end-to-end evidence is in the PR/report, not here (matches this repo's "never ask
you to paste a secret" rule — I can't complete OAuth myself even for testing).
