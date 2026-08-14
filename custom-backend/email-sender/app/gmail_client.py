"""Gmail API sending — OAuth structure + config points only; no real credentials required to
import/run this module. See README.md "What I need from you" for exactly what's missing.

Flow: a one-time browser consent (oauth_start_url → Google → oauth_exchange_code, done once by a
human) mints a refresh_token, stored server-side (OAuthCredential row, never returned in any API
response). Every send exchanges that refresh_token for a short-lived access_token (refresh_access_token)
then calls users.messages.send with a base64url-encoded RFC 2822 MIME message.
"""
import base64
import os
from email.mime.text import MIMEText
from typing import List, Optional

import httpx

CLIENT_ID = os.environ.get("GMAIL_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("GMAIL_CLIENT_SECRET", "")
REDIRECT_URI = os.environ.get("GMAIL_REDIRECT_URI", "http://localhost:9105/oauth/gmail/callback")
SCOPE = "https://www.googleapis.com/auth/gmail.send"

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailNotConfigured(Exception):
    """GMAIL_CLIENT_ID/GMAIL_CLIENT_SECRET are unset — the OAuth app registration is missing."""


class GmailSendFailed(Exception):
    pass


def is_configured() -> bool:
    return bool(CLIENT_ID and CLIENT_SECRET)


def oauth_start_url(state: Optional[str] = None) -> str:
    if not is_configured():
        raise GmailNotConfigured("GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET are not set")
    params = {
        "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent",
    }
    if state:
        params["state"] = state
    return AUTH_URL + "?" + httpx.QueryParams(params).__str__()


async def exchange_code_for_refresh_token(code: str) -> str:
    """Called once, from the OAuth callback, with the code Google just issued. Returns the
    refresh_token to persist — the caller stores it, this function never does (no DB import here,
    keeps this module a pure OAuth/HTTP client, easy to unit test)."""
    if not is_configured():
        raise GmailNotConfigured("GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET are not set")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(TOKEN_URL, data={
            "code": code, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI, "grant_type": "authorization_code",
        })
    if r.status_code != 200:
        raise GmailSendFailed(f"token exchange failed ({r.status_code}): {r.text[:300]}")
    body = r.json()
    refresh_token = body.get("refresh_token")
    if not refresh_token:
        raise GmailSendFailed(
            "Google did not return a refresh_token — this happens on a re-consent without "
            "prompt=consent/access_type=offline having been granted the FIRST time; revoke the "
            "app's access at https://myaccount.google.com/permissions and try again"
        )
    return refresh_token


async def _refresh_access_token(refresh_token: str) -> str:
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(TOKEN_URL, data={
            "refresh_token": refresh_token, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
            "grant_type": "refresh_token",
        })
    if r.status_code != 200:
        raise GmailSendFailed(f"access-token refresh failed ({r.status_code}): {r.text[:300]}")
    access_token = r.json().get("access_token")
    if not access_token:
        raise GmailSendFailed("token refresh response carried no access_token")
    return access_token


def _build_raw_message(*, to: List[str], subject: str, body_markdown: str, sender: Optional[str] = None) -> str:
    msg = MIMEText(body_markdown, "plain", "utf-8")
    msg["to"] = ", ".join(to)
    msg["subject"] = subject
    if sender:
        msg["from"] = sender
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


async def send_email(*, refresh_token: str, to: List[str], subject: str, body_markdown: str) -> None:
    if not is_configured():
        raise GmailNotConfigured("GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET are not set")
    access_token = await _refresh_access_token(refresh_token)
    raw = _build_raw_message(to=to, subject=subject, body_markdown=body_markdown)
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            SEND_URL, headers={"Authorization": f"Bearer {access_token}"}, json={"raw": raw},
        )
    if r.status_code >= 300:
        raise GmailSendFailed(f"Gmail send failed ({r.status_code}): {r.text[:300]}")
