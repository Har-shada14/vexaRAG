"""email-sender — sends generated meeting notes to attendees via Gmail API / plain SMTP.

Built as a separate service because Vexa has NO email-sending capability at all (confirmed by
codebase search: no SMTP client, no mail-sending library anywhere in vexa/ — its webhooks deliver
only to the account owner's own registered URL, never to attendee addresses).

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and of every other
custom-backend service — no shared imports, no shared process.

The SMTP (Teams meetings' organizer side) path is the fully-built one: per-recipient sending with
retry/backoff + failure-type classification, a batch-level + per-recipient audit trail, a
GET /status endpoint and a POST /retry endpoint for the meeting page's status widget, and an admin
failure notification. It sends through a single generic mailbox (SMTP_HOST/PORT/USERNAME/
PASSWORD/FROM_ADDRESS) — no per-user OAuth consent, unlike the Gmail path below.

This used to be a Microsoft Graph API integration (per-user OAuth, /me/sendMail) — replaced with
plain SMTP because completing and maintaining a per-user Graph OAuth consent for a single internal
mailbox added real operational fragility (a one-time browser login, a refresh token that can be
silently revoked) for no benefit a generic mailbox's app-password doesn't already cover just as
well. graph_client.py is kept, UNUSED for email, as a reference/starting point for a real future
need: Teams chat ingestion, which will need its own Graph OAuth (different scope, different
endpoints) — see graph_client.py's own docstring.

The Gmail path is unchanged from the original scaffold (single batch send, no retry
classification) — untouched by this SMTP migration, which is Teams/SMTP-specific per the task.
"""
import asyncio
import logging
import os
from typing import Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()  # MUST run before importing modules below — they read MS_CLIENT_ID etc. at import time

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import gmail_client, notify_client, smtp_client
from .consent_client import ConsentNotGranted, require_consent
from .db import Base, engine, get_db
from .meeting_client import MeetingLookupFailed, fetch_attendees, fetch_meeting_context
from .models import OAuthCredential, RecipientOutcome, SendLog
from .notes_client import NotesUnavailable, build_subject, get_or_generate_notes, notes_to_email_html
from .schemas import MeetingEmailStatusOut, OAuthStatusOut, RecipientStatusOut, RetryIn, SendIn, SendLogOut

logger = logging.getLogger("email-sender")

# Which provider a platform routes to. Reliable signal per platform, but override-able (the task
# spec explicitly allows "make this configurable if that's not a reliable signal") for platforms
# where the organizer's real mailbox provider isn't implied by the meeting platform.
_PLATFORM_PROVIDER = {"google_meet": "gmail", "teams": "smtp"}
DEFAULT_PROVIDER = os.environ.get("EMAIL_PROVIDER_DEFAULT", "gmail")

MAX_TRANSIENT_RETRIES = int(os.environ.get("EMAIL_MAX_TRANSIENT_RETRIES", "3"))
BACKOFF_SECONDS = [float(x) for x in os.environ.get("EMAIL_RETRY_BACKOFF_SECONDS", "2,5,10").split(",")]

app = FastAPI(title="email-sender")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


def _ensure_schema_patches() -> None:
    """Base.metadata.create_all only creates missing TABLES, never adds a missing COLUMN to a
    table that already exists — `send_log.user_id` was added to the SendLog model after this
    service's `send_log` table already existed, so every `_log_send()` call (EVERY /send and
    /send/retry invocation, success or failure) has been raising
    `psycopg.errors.UndefinedColumn: column send_log.user_id does not exist` ever since. Patched
    in directly, once, at startup — same pattern as knowledge-base's own `_ensure_schema_patches`.
    Postgres only — a fresh sqlite test DB gets the column for free from the model via create_all."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE send_log ADD COLUMN IF NOT EXISTS user_id INTEGER"))


_ensure_schema_patches()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "email-sender"}


# ── OAuth (Gmail only — Teams/SMTP has no per-user consent flow) + SMTP config status ───────────

@app.get("/oauth/status", response_model=OAuthStatusOut)
def oauth_status(db: Session = Depends(get_db)) -> OAuthStatusOut:
    gmail_row = db.get(OAuthCredential, "gmail")
    return OAuthStatusOut(
        gmail_configured=gmail_client.is_configured() and gmail_row is not None,
        smtp_configured=smtp_client.is_configured(),
    )


@app.get("/oauth/gmail/start")
def gmail_oauth_start() -> RedirectResponse:
    try:
        return RedirectResponse(gmail_client.oauth_start_url())
    except gmail_client.GmailNotConfigured as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/oauth/gmail/callback")
async def gmail_oauth_callback(code: str = Query(...), db: Session = Depends(get_db)) -> dict:
    try:
        refresh_token = await gmail_client.exchange_code_for_refresh_token(code)
    except (gmail_client.GmailNotConfigured, gmail_client.GmailSendFailed) as e:
        raise HTTPException(status_code=502, detail=str(e))
    row = db.get(OAuthCredential, "gmail")
    if row is None:
        row = OAuthCredential(provider="gmail")
        db.add(row)
    row.refresh_token = refresh_token
    db.commit()
    return {"configured": True, "provider": "gmail"}  # never echoes the token itself


# NOTE: /oauth/graph/start and /oauth/graph/callback were removed here (COR-?: Graph → SMTP
# migration) — SMTP has no per-user OAuth consent step at all, just the SMTP_* env vars checked
# by smtp_client.is_configured(). graph_client.py itself is kept, unused for email, as a
# reference/starting point for a real future need (Teams chat ingestion) — see main.py's own
# module docstring and graph_client.py's docstring for why.


# ── sending ────────────────────────────────────────────────────────────────────────────────────

def _provider_for(platform: str) -> str:
    return _PLATFORM_PROVIDER.get(platform, DEFAULT_PROVIDER)


def _log_send(db: Session, *, meeting_id: str, platform: str, provider: str, recipients: List[str],
              subject: str, status: str, user_id: Optional[int] = None, error: Optional[str] = None) -> SendLog:
    row = SendLog(meeting_id=meeting_id, platform=platform, provider=provider, user_id=user_id,
                   recipients=recipients, subject=subject, status=status, error=error)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


async def _send_with_retry_classification(
    recipients: List[str], subject: str, html_body: str,
) -> Dict[str, dict]:
    """Rounds of smtp_client.send_to_each, retrying only the recipients that came back
    classified as transient (or unclassified — treated as transient so nothing silently vanishes
    unhandled), up to MAX_TRANSIENT_RETRIES, with backoff between rounds. Bad-recipient and auth
    outcomes are terminal on the first round — retrying a syntactically-invalid address or bad
    mailbox credentials can't ever succeed."""
    pending = list(recipients)
    outcomes: Dict[str, dict] = {}
    attempts: Dict[str, int] = {e: 0 for e in recipients}

    for round_num in range(MAX_TRANSIENT_RETRIES + 1):
        if not pending:
            break
        results = await smtp_client.send_to_each(recipients=pending, subject=subject, html_body=html_body)
        next_pending: List[str] = []
        for email in pending:
            attempts[email] += 1
            result = results[email]
            if result.ok:
                outcomes[email] = {"status": "sent", "error": None, "attempts": attempts[email]}
            elif isinstance(result.error, smtp_client.SmtpAuthError):
                outcomes[email] = {"status": "failed_auth", "error": str(result.error), "attempts": attempts[email]}
            elif isinstance(result.error, smtp_client.SmtpBadRecipientError):
                outcomes[email] = {"status": "failed_bad_recipient", "error": str(result.error), "attempts": attempts[email]}
            elif round_num < MAX_TRANSIENT_RETRIES:
                next_pending.append(email)  # transient (or unclassified) — worth another round
            else:
                outcomes[email] = {"status": "failed_transient", "error": str(result.error), "attempts": attempts[email]}
        pending = next_pending
        if pending:
            await asyncio.sleep(BACKOFF_SECONDS[min(round_num, len(BACKOFF_SECONDS) - 1)])

    return outcomes


async def _perform_smtp_send(
    db: Session, *, meeting_id: str, platform: str, user_id: int,
    only_recipients: Optional[List[str]] = None, only_subject: Optional[str] = None,
) -> SendLog:
    """The one SMTP send path — used by both POST /send (fresh) and POST /send/.../retry (scoped
    to specific recipients, reusing the original subject so a retry never reads as a different
    email). Raises ConsentNotGranted / MeetingLookupFailed / NotesUnavailable — the caller logs +
    translates those to the right HTTP status, since a retry logs a different SendLog shape than a
    fresh send would on the same failure."""
    await require_consent(meeting_id)

    if only_recipients is not None:
        recipients = only_recipients
        subject = only_subject or f"Meeting notes: {meeting_id}"
    else:
        ctx = await fetch_meeting_context(platform, meeting_id, user_id)
        recipients = [a["email"] for a in ctx["attendees"] if a.get("email")]
        subject = build_subject(title=ctx["title"], start_time=ctx["start_time"], native_meeting_id=meeting_id)

    if not recipients:
        return _log_send(db, meeting_id=meeting_id, platform=platform, provider="smtp", user_id=user_id,
                          recipients=[], subject=subject, status="skipped_no_attendees")

    if not smtp_client.is_configured():
        detail = "SMTP is not configured — set SMTP_HOST/SMTP_PORT/SMTP_USERNAME/SMTP_PASSWORD/SMTP_FROM_ADDRESS, see README.md"
        # notify_client.notify_failure can't help here — it sends its own admin alert THROUGH the
        # same generic mailbox that's exactly what's missing (chicken-and-egg). This log line is
        # the only proactive signal for this failure mode; without it, "not configured" is only
        # ever discoverable by querying send_log/GET /status directly.
        logger.critical("send skipped for meeting '%s': %s", meeting_id, detail)
        return _log_send(db, meeting_id=meeting_id, platform=platform, provider="smtp", user_id=user_id,
                          recipients=recipients, subject=subject, status="skipped_not_configured", error=detail)

    notes = await get_or_generate_notes(platform, meeting_id, user_id)
    html_body = notes_to_email_html(notes)

    outcomes = await _send_with_retry_classification(recipients, subject, html_body)

    sent = [e for e, o in outcomes.items() if o["status"] == "sent"]
    failed = [{"email": e, **o} for e, o in outcomes.items() if o["status"] != "sent"]
    overall = "sent" if not failed else ("failed" if not sent else "partially_sent")

    row = _log_send(db, meeting_id=meeting_id, platform=platform, provider="smtp", user_id=user_id,
                     recipients=recipients, subject=subject, status=overall,
                     error=(f"{len(failed)}/{len(recipients)} recipient(s) failed" if failed else None))
    for email, outcome in outcomes.items():
        db.add(RecipientOutcome(send_log_id=row.id, meeting_id=meeting_id, email=email,
                                 status=outcome["status"], error=outcome["error"], attempts=outcome["attempts"]))
    db.commit()

    if failed:
        await notify_client.notify_failure(meeting_id=meeting_id, subject=subject, failed=failed)

    return row


async def _send_legacy(db: Session, native_meeting_id: str, body: SendIn, provider: str) -> SendLog:
    """The original Gmail path — a single batch send, no retry/classification. Unchanged by the
    Graph->SMTP migration: this is the ONLY caller left once Teams routes through smtp_client
    (provider is always "gmail" here now — google_meet is the only platform still mapped to it)."""
    await require_consent(native_meeting_id)  # raises ConsentNotGranted -> caller returns 403

    try:
        attendees = await fetch_attendees(body.platform, native_meeting_id, body.user_id)
    except MeetingLookupFailed as e:
        raise HTTPException(status_code=502, detail=str(e))

    recipients = [a["email"] for a in attendees if a.get("email")]
    subject = f"Meeting notes: {native_meeting_id}"

    if not recipients:
        return _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider=provider,
                          user_id=body.user_id, recipients=[], subject=subject, status="skipped_no_attendees")

    if not gmail_client.is_configured():
        return _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider=provider,
                          user_id=body.user_id, recipients=recipients, subject=subject,
                          status="skipped_not_configured", error=f"{provider} OAuth app credentials are not set — see README.md")

    cred = db.get(OAuthCredential, provider)
    if cred is None:
        return _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider=provider,
                          user_id=body.user_id, recipients=recipients, subject=subject,
                          status="skipped_not_configured",
                          error=f"no {provider} refresh token on file — complete GET /oauth/{provider}/start first")

    try:
        notes = await get_or_generate_notes(body.platform, native_meeting_id, body.user_id)
    except NotesUnavailable as e:
        raise HTTPException(status_code=502, detail=str(e))
    from .notes_client import notes_to_email_body
    email_body = notes_to_email_body(notes)

    try:
        await gmail_client.send_email(refresh_token=cred.refresh_token, to=recipients, subject=subject, body_markdown=email_body)
    except Exception as e:  # noqa: BLE001 — every outcome is logged, never silently swallowed
        return _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider=provider,
                          user_id=body.user_id, recipients=recipients, subject=subject, status="failed", error=str(e))

    return _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider=provider,
                      user_id=body.user_id, recipients=recipients, subject=subject, status="sent")


@app.post("/send/{native_meeting_id}")
async def send(native_meeting_id: str, body: SendIn, db: Session = Depends(get_db)) -> dict:
    provider = _provider_for(body.platform)

    if provider != "smtp":
        try:
            row = await _send_legacy(db, native_meeting_id, body, provider)
        except ConsentNotGranted as e:
            _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider=provider,
                       user_id=body.user_id, recipients=[], subject="", status="skipped_consent_denied", error=str(e))
            raise HTTPException(status_code=403, detail=str(e))
        return SendLogOut.model_validate(row, from_attributes=True).model_dump(mode="json")

    try:
        row = await _perform_smtp_send(db, meeting_id=native_meeting_id, platform=body.platform, user_id=body.user_id)
    except ConsentNotGranted as e:
        _log_send(db, meeting_id=native_meeting_id, platform=body.platform, provider="smtp", user_id=body.user_id,
                   recipients=[], subject="", status="skipped_consent_denied", error=str(e))
        raise HTTPException(status_code=403, detail=str(e))
    except MeetingLookupFailed as e:
        raise HTTPException(status_code=502, detail=str(e))
    except NotesUnavailable as e:
        raise HTTPException(status_code=502, detail=str(e))
    return SendLogOut.model_validate(row, from_attributes=True).model_dump(mode="json")


@app.post("/send/{native_meeting_id}/retry")
async def retry(native_meeting_id: str, body: RetryIn = RetryIn(), db: Session = Depends(get_db)) -> dict:
    """Manual retry — the meeting page's Retry button. With no `email`, retries every recipient
    that isn't currently "sent" for this meeting (never re-sends to someone who already got it).
    With `email`, retries only that one address."""
    last = (
        db.query(SendLog).filter(SendLog.meeting_id == native_meeting_id).order_by(SendLog.sent_at.desc()).first()
    )
    if last is None:
        raise HTTPException(status_code=404, detail=f"no prior send attempt for meeting '{native_meeting_id}' to retry")

    platform = body.platform or last.platform
    user_id = body.user_id if body.user_id is not None else last.user_id
    if user_id is None:
        raise HTTPException(status_code=422, detail="user_id could not be determined — pass it explicitly")

    provider = _provider_for(platform)
    if provider != "smtp":
        raise HTTPException(status_code=400, detail="manual retry is only implemented for the smtp provider")

    only_recipients: Optional[List[str]] = None
    only_subject: Optional[str] = None
    if body.email:
        only_recipients = [body.email]
        only_subject = last.subject or None
    else:
        rows = (
            db.query(RecipientOutcome)
            .filter(RecipientOutcome.meeting_id == native_meeting_id)
            .order_by(RecipientOutcome.created_at.asc())
            .all()
        )
        latest: Dict[str, RecipientOutcome] = {r.email: r for r in rows}
        pending = [email for email, r in latest.items() if r.status != "sent"]
        if pending:
            only_recipients = pending
            only_subject = last.subject or None
        # else: nothing recorded as not-sent (either never attempted per-recipient, e.g. a prior
        # skipped_* attempt, or everything already sent) — fall through to a full fresh send.

    try:
        row = await _perform_smtp_send(
            db, meeting_id=native_meeting_id, platform=platform, user_id=user_id,
            only_recipients=only_recipients, only_subject=only_subject,
        )
    except ConsentNotGranted as e:
        _log_send(db, meeting_id=native_meeting_id, platform=platform, provider="smtp", user_id=user_id,
                   recipients=[], subject="", status="skipped_consent_denied", error=str(e))
        raise HTTPException(status_code=403, detail=str(e))
    except MeetingLookupFailed as e:
        raise HTTPException(status_code=502, detail=str(e))
    except NotesUnavailable as e:
        raise HTTPException(status_code=502, detail=str(e))
    return SendLogOut.model_validate(row, from_attributes=True).model_dump(mode="json")


@app.get("/sends/{native_meeting_id}", response_model=List[SendLogOut])
def list_sends(native_meeting_id: str, db: Session = Depends(get_db)) -> List[SendLog]:
    rows = db.query(SendLog).filter(SendLog.meeting_id == native_meeting_id).order_by(SendLog.sent_at.desc()).all()
    return rows


@app.get("/status/{native_meeting_id}", response_model=MeetingEmailStatusOut)
def get_status(native_meeting_id: str, db: Session = Depends(get_db)) -> MeetingEmailStatusOut:
    """The one call the meeting page's status widget needs: current true state (not yet sent /
    sent / partially sent / failed / consent-denied), per-recipient detail, and whether a Retry
    is even actionable right now."""
    last = (
        db.query(SendLog).filter(SendLog.meeting_id == native_meeting_id).order_by(SendLog.sent_at.desc()).first()
    )
    if last is None:
        return MeetingEmailStatusOut(
            meeting_id=native_meeting_id, overall_status="not_sent", total_recipients=0, sent_count=0,
        )

    rows = (
        db.query(RecipientOutcome)
        .filter(RecipientOutcome.meeting_id == native_meeting_id)
        .order_by(RecipientOutcome.created_at.asc())
        .all()
    )
    latest: Dict[str, RecipientOutcome] = {r.email: r for r in rows}  # later rows overwrite earlier

    if not latest:
        # The last attempt never reached per-recipient sending (a gate-level skip) — surface that
        # status directly rather than pretending nothing happened.
        return MeetingEmailStatusOut(
            meeting_id=native_meeting_id, overall_status=last.status, total_recipients=0, sent_count=0,
            subject=last.subject or None, last_attempt_at=last.sent_at,
            can_retry=last.status not in ("sent",) and last.user_id is not None,
        )

    sent_count = sum(1 for r in latest.values() if r.status == "sent")
    total = len(latest)
    overall = "sent" if sent_count == total else ("failed" if sent_count == 0 else "partially_sent")
    return MeetingEmailStatusOut(
        meeting_id=native_meeting_id, overall_status=overall, total_recipients=total, sent_count=sent_count,
        subject=last.subject, last_attempt_at=max(r.created_at for r in latest.values()),
        recipients=[
            RecipientStatusOut(email=r.email, status=r.status, error=r.error, attempts=r.attempts, updated_at=r.created_at)
            for r in latest.values()
        ],
        can_retry=sent_count < total and last.user_id is not None,
    )
