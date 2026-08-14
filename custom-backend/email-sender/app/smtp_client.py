"""Plain SMTP sending — replaces Microsoft Graph as email-sender's "fully-built" provider for
Teams meetings: a single generic mailbox (SMTP_HOST/PORT/USERNAME/PASSWORD/FROM_ADDRESS), no
per-user OAuth consent, no refresh tokens, no OAuthCredential DB row at all.

Mirrors graph_client.py's exact per-recipient send-with-classification shape (send_to_each: one
connection opened once, reused across every recipient in the call, so one bad address can't sink
the rest — same rationale as Graph's own send_to_each docstring) so main.py's retry/backoff/
status-widget logic needed ZERO changes beyond swapping which client it calls and dropping the
now-unnecessary refresh_token parameter (SMTP has no per-call token — it's fixed server config).

Uses stdlib smtplib + email.mime — no new dependency for a synchronous SMTP submission. Port 465
uses implicit TLS (SMTP_SSL); anything else (587, 25, ...) uses STARTTLS — the two schemes every
mainstream provider (Gmail, Outlook.com, Zoho, a generic relay) supports for app-password auth.
smtplib is blocking, so every call here runs off the event loop via asyncio.to_thread, keeping
this module's public functions async to match graph_client's interface exactly.
"""
import asyncio
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, List, Optional

SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT") or "587")
SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM_ADDRESS = os.environ.get("SMTP_FROM_ADDRESS", "")

# RFC-5322-ish, deliberately permissive — same regex/rationale as graph_client.py's own
# is_syntactically_valid_email (duplicated here, not imported, so this module has no dependency
# on the deprecated-for-email graph_client at all).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SmtpNotConfigured(Exception):
    """SMTP_HOST/USERNAME/PASSWORD/FROM_ADDRESS are unset — the generic mailbox isn't set up."""


class SmtpSendFailed(Exception):
    """Unclassified send failure — not auth, not a recognized bad-recipient shape, not a
    recognized transient shape. Treated as permanent (no automatic retry) by the caller."""


class SmtpAuthError(SmtpSendFailed):
    """The mailbox rejected SMTP_USERNAME/SMTP_PASSWORD (or the app password was revoked).
    Permanent until a human fixes the credentials — never worth retrying automatically."""


class SmtpBadRecipientError(SmtpSendFailed):
    """The recipient address itself is the problem (malformed, or the server refused it as
    invalid/nonexistent). Permanent for that address only — every other recipient is unaffected."""


class SmtpTransientError(SmtpSendFailed):
    """A connection/timeout/4xx-equivalent failure — worth a bounded number of retries with
    backoff."""


def is_configured() -> bool:
    return bool(SMTP_HOST and SMTP_USERNAME and SMTP_PASSWORD and SMTP_FROM_ADDRESS)


def is_syntactically_valid_email(address: str) -> bool:
    return bool(_EMAIL_RE.match((address or "").strip()))


def _classify_exception(e: Exception) -> SmtpSendFailed:
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return SmtpAuthError(f"SMTP auth error: {e}")
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return SmtpBadRecipientError(f"SMTP server refused recipient: {e}")
    if isinstance(e, smtplib.SMTPResponseException):
        code = e.smtp_code
        if 400 <= code < 500:
            return SmtpTransientError(f"SMTP transient error ({code}): {e.smtp_error!r}")
        return SmtpSendFailed(f"SMTP error ({code}): {e.smtp_error!r}")
    if isinstance(e, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, OSError, TimeoutError)):
        return SmtpTransientError(f"SMTP connection error: {e}")
    return SmtpSendFailed(f"SMTP send failed: {e}")


def _build_message(to: str, subject: str, html_body: str) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM_ADDRESS
    msg["To"] = to
    msg.attach(MIMEText(html_body, "html"))
    return msg


def _connect_sync() -> smtplib.SMTP:
    """The one "get a ready-to-send connection" step — mirrors graph_client's
    `_refresh_access_token`'s role. Port 465 = implicit TLS; anything else = STARTTLS."""
    if SMTP_PORT == 465:
        conn = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15)
    else:
        conn = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15)
        conn.starttls()
    conn.login(SMTP_USERNAME, SMTP_PASSWORD)
    return conn


def _deliver_one_sync(conn: smtplib.SMTP, to: str, subject: str, html_body: str) -> None:
    """The atomic per-recipient send over an ALREADY-OPEN connection — mirrors graph_client's
    `_send_one(access_token, to, subject, html_body)`."""
    msg = _build_message(to, subject, html_body)
    conn.sendmail(SMTP_FROM_ADDRESS, [to], msg.as_string())


class RecipientSendResult:
    __slots__ = ("email", "ok", "error")

    def __init__(self, email: str, ok: bool, error: Optional[SmtpSendFailed] = None):
        self.email = email
        self.ok = ok
        self.error = error


def _send_to_each_sync(recipients: List[str], subject: str, html_body: str) -> Dict[str, RecipientSendResult]:
    if not is_configured():
        raise SmtpNotConfigured("SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD / SMTP_FROM_ADDRESS are not set")

    try:
        conn = _connect_sync()
    except Exception as e:  # noqa: BLE001
        err = e if isinstance(e, SmtpSendFailed) else _classify_exception(e)
        return {email: RecipientSendResult(email, ok=False, error=err) for email in recipients}

    results: Dict[str, RecipientSendResult] = {}
    auth_broke_mid_loop: Optional[SmtpAuthError] = None
    try:
        for email in recipients:
            if auth_broke_mid_loop is not None:
                # Short-circuit: an auth failure means the mailbox login is bad for every
                # subsequent recipient too — burning one more attempt to confirm that again
                # would only add noise, not information (mirrors graph_client's own reasoning).
                results[email] = RecipientSendResult(email, ok=False, error=auth_broke_mid_loop)
                continue
            if not is_syntactically_valid_email(email):
                results[email] = RecipientSendResult(
                    email, ok=False, error=SmtpBadRecipientError(f"'{email}' is not a syntactically valid email address"),
                )
                continue
            try:
                _deliver_one_sync(conn, email, subject, html_body)
                results[email] = RecipientSendResult(email, ok=True)
            except Exception as e:  # noqa: BLE001
                err = e if isinstance(e, SmtpSendFailed) else _classify_exception(e)
                if isinstance(err, SmtpAuthError):
                    auth_broke_mid_loop = err
                results[email] = RecipientSendResult(email, ok=False, error=err)
    finally:
        try:
            conn.quit()
        except Exception:  # noqa: BLE001 — closing a possibly-already-broken connection must not raise
            pass
    return results


async def send_to_each(*, recipients: List[str], subject: str, html_body: str) -> Dict[str, RecipientSendResult]:
    """Sends individually to each recipient over ONE connection opened once and reused across the
    loop (mirrors graph_client.send_to_each's "refresh once, reuse" design) — see module docstring
    for why per-recipient isolation matters. Runs the blocking smtplib work in a thread so it
    never stalls the event loop."""
    return await asyncio.to_thread(_send_to_each_sync, recipients, subject, html_body)


def _send_one_sync(to: str, subject: str, html_body: str) -> None:
    if not is_configured():
        raise SmtpNotConfigured("SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD / SMTP_FROM_ADDRESS are not set")
    try:
        conn = _connect_sync()
    except Exception as e:  # noqa: BLE001
        raise (e if isinstance(e, SmtpSendFailed) else _classify_exception(e)) from e
    try:
        _deliver_one_sync(conn, to, subject, html_body)
    except Exception as e:  # noqa: BLE001
        raise (e if isinstance(e, SmtpSendFailed) else _classify_exception(e)) from e
    finally:
        try:
            conn.quit()
        except Exception:  # noqa: BLE001
            pass


async def send_one(to: str, subject: str, html_body: str) -> None:
    """Single ad-hoc send — used by notify_client for the admin failure alert (low-volume enough
    that a dedicated connection per call is simplest and correct)."""
    await asyncio.to_thread(_send_one_sync, to, subject, html_body)
