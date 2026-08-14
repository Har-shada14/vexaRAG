"""Notifies the account owner (ADMIN_NOTIFY_EMAIL) when a send genuinely fails, by reusing the
SAME provider send path that's already working for real mail — no separate notification channel
to configure or that could itself be the thing that's broken. Guarded to never raise: a failed
notification about a failure must not become a second, louder failure. If the notify send itself
can't go out (e.g. the failure WAS an auth error, so the mailbox is unusable right now), this
falls back to a CRITICAL log line, which is the one channel that can't fail to configure."""
import logging
import os
from typing import List

from . import smtp_client

logger = logging.getLogger("email-sender.notify")

ADMIN_NOTIFY_EMAIL = os.environ.get("ADMIN_NOTIFY_EMAIL", "")


def is_configured() -> bool:
    return bool(ADMIN_NOTIFY_EMAIL)


async def notify_failure(*, meeting_id: str, subject: str, failed: List[dict]) -> None:
    """`failed` is a list of {"email": str, "status": str, "error": str} — the recipients that did
    NOT end up "sent" for this meeting's send attempt."""
    if not failed:
        return
    lines = [f"Email send for meeting '{meeting_id}' had {len(failed)} failed recipient(s):", ""]
    for f in failed:
        lines.append(f"  - {f['email']}: {f['status']} — {f.get('error', '(no detail)')}")
    body_text = "\n".join(lines)
    body_html = "<pre style=\"font-family:monospace;font-size:13px\">" + "\n".join(
        _escape(l) for l in lines
    ) + "</pre>"

    if not is_configured():
        logger.critical("ADMIN_NOTIFY_EMAIL not set — failure notification NOT sent. %s", body_text)
        return

    try:
        await smtp_client.send_one(
            to=ADMIN_NOTIFY_EMAIL,
            subject=f"[email-sender] send failure — meeting {meeting_id}",
            html_body=body_html,
        )
    except Exception as e:  # noqa: BLE001 — a notification about a failure must never itself raise
        logger.critical(
            "failed to send admin failure notification for meeting '%s' (falling back to this log "
            "line as the notification): %s\n%s", meeting_id, e, body_text,
        )


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
