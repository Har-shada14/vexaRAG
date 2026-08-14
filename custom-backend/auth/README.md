# auth

Registration, login, password reset, and JWT session issuance for the custom product
(everything outside Vexa's own identity system — Vexa's admin-api is not reused here
since this product's users and Vexa's self-host users are different concerns).

## Status

Built: `/register`, `/login`, `/refresh`, `/logout`, `/password-reset/request`,
`/password-reset/confirm`, `/me`, `/health`. Real Postgres store, bcrypt password hashing,
JWT access tokens + DB-backed revocable/rotating refresh tokens. Tested (`tests/test_auth.py`,
`pytest`) and verified end-to-end against a live instance + real Postgres.

## Run

```bash
cd custom-backend/auth
docker compose up -d          # starts Postgres on localhost:5462 (own container/volume)
pip install -r requirements.txt
AUTH_JWT_SECRET=<a real random secret> uvicorn app.main:app --reload --port 9101
```

`AUTH_JWT_SECRET` is **required** — the process refuses to start without it (no insecure
default; anyone who knows the secret can forge a session for any user, so it must not ship
with a predictable fallback baked into the repo). Generate one with e.g.
`python -c "import secrets; print(secrets.token_urlsafe(32))"` and keep it stable across
restarts in any environment where existing sessions/tokens should keep working.

## Config (env vars)

| Var | Default | What |
|---|---|---|
| `AUTH_DATABASE_URL` | `postgresql+psycopg://vexa_custom:vexa_custom@localhost:5462/auth` | this service's own store |
| `AUTH_JWT_SECRET` | **required, no default** | signs/verifies access tokens |

## Endpoints

- `POST /register` — body `{email, password}`. Validates email format (Pydantic `EmailStr`)
  and password policy (see below). 409 with a clear message on a duplicate email (case-insensitive).
- `POST /login` — body `{email, password}`. Returns `{access_token, refresh_token, token_type,
  expires_at}` on success. On failure (wrong password OR unknown email) returns the exact same
  401 `"Invalid email or password."` — deliberately generic to avoid user enumeration, including
  via response timing (a dummy bcrypt verify runs on the "unknown email" path so it costs about
  the same as a real one).
- `POST /refresh` — body `{refresh_token}`. Issues a fresh access+refresh pair and **revokes the
  refresh token it was given** (rotation) — reusing an old refresh token after it's been rotated
  fails, so a stolen-and-replayed old token is detectable rather than silently accepted.
- `POST /logout` — body `{refresh_token}`. Revokes it. Idempotent (same response whether or not
  it was already revoked/never existed).
- `GET /me` — `Authorization: Bearer <access_token>`. Resolves "who is this request from" — the
  JWT-verification dependency other custom-backend services (or a frontend) can call instead of
  trusting a raw client-supplied identity.
- `POST /password-reset/request` — body `{email}`. Always returns the same generic message
  regardless of whether the account exists (same anti-enumeration reasoning as `/login`). If it
  does exist, generates a single-use token valid 30 minutes and **logs it** (see TEMPORARY note
  below) rather than emailing it.
- `POST /password-reset/confirm` — body `{token, new_password}`. Validates the token (exists,
  not expired, not already used), updates the password (hashed), marks the token used. A second
  attempt with the same token is rejected.

## TEMPORARY: password reset is logged, not emailed

`email-sender` has no generic "send an arbitrary email" endpoint yet — its only send path
(`POST /send/{native_meeting_id}`) is hard-wired to the meeting-notes-to-attendees workflow
(consent check, attendee lookup, notes lookup) and doesn't fit a password-reset email at all.
Until `email-sender` grows a generic send endpoint (or this service integrates with it some
other way), `/password-reset/request` logs the reset link/token via `logger.warning` instead —
clearly marked in both the code and here so it isn't mistaken for the real, finished behavior.

## Password policy

Minimum 10 characters + at least one digit + at least one symbol. Chosen over the requester's
literal proposal (min length + digit + symbol, no explicit minimum stated) by picking 10 as the
minimum rather than a shorter traditional default like 8 — an 8-character floor is now widely
considered too short (see NIST SP 800-63B's general push toward length over complexity rules).
Case-mixing is deliberately **not** required: once length + digit + symbol are already
mandatory, requiring both cases too adds user friction without much additional real-world
resistance, and modern guidance increasingly drops mandatory case-mixing rules entirely.

## Sessions

Access tokens: JWT (HS256), 24-hour expiry, `sub`=user id. Refresh tokens: opaque random
tokens (NOT JWTs — deliberately, so they're only usable through this service's own DB-backed
lookup, which is what makes revocation/rotation possible), 30-day expiry, rotated on every use.
There was no existing refresh-token pattern anywhere else in custom-backend to match (checked —
admin-api's own bearer tokens don't expire or rotate at all), so this is a fresh, standard
design (rotation + server-side revocability), not a house convention.

## Next

- A generic send-email endpoint on `email-sender` (or equivalent), then wire
  `/password-reset/request` to it for real and remove the `logger.warning` stand-in.
- Alembic migrations (deferred — `Base.metadata.create_all` is the MVP, same as every other
  custom-backend service).
- Rate-limiting on `/login` and `/password-reset/request` (not built — no existing
  rate-limiting infra anywhere in custom-backend to hook into yet).
