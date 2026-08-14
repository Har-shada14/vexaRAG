"""Microsoft Graph sending — UNUSED FOR EMAIL as of the Graph->SMTP migration (main.py's own
module docstring explains why: a per-user OAuth consent for a single internal mailbox added real
operational fragility a generic mailbox's app-password doesn't have, for no benefit). Nothing in
main.py imports this module anymore; /oauth/graph/start and /oauth/graph/callback were removed.

Kept, deliberately not deleted, as a reference/starting point for a REAL future need: Teams chat
ingestion will need its own Graph OAuth (Chat.Read/ChannelMessage.Read.All-type scopes, different
endpoints than /me/sendMail) — the authorize-URL / code-exchange / refresh-token boilerplate below
is the reusable part; the SCOPE constant and the send-specific functions (send_email, _send_one,
send_to_each) would NOT carry over as-is and are not meant to.

Mirrors gmail_client.py's shape (start URL / exchange code / refresh / send) for the Outlook/
Microsoft 365 path (Teams meetings' organizer side, when this was still in use).

Sending is per-recipient (send_to_each), not one batch sendMail call to every attendee: Graph's
sendMail has no partial-success response — one malformed recipient fails the WHOLE call — so
isolating a bad address to "skip that one, still send to the rest" requires one Graph call per
recipient. The access token is refreshed once per send_to_each invocation and reused across the
loop; a mid-loop 401 (token revoked between refresh and send, or clock skew) still gets classified
as GraphAuthError per-recipient rather than silently corrupting later recipients' results.
"""
import os
import re
from typing import Dict, List, Optional

import httpx

CLIENT_ID = os.environ.get("MS_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("MS_CLIENT_SECRET", "")
TENANT_ID = os.environ.get("MS_TENANT_ID", "common")
REDIRECT_URI = os.environ.get("MS_REDIRECT_URI", "http://localhost:9105/oauth/graph/callback")
SCOPE = "Mail.Send offline_access User.Read"

AUTH_URL = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/authorize"
TOKEN_URL = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
SEND_URL = "https://graph.microsoft.com/v1.0/me/sendMail"

# RFC-5322-ish, deliberately permissive (this rejects "not-an-email", not edge-case-valid-but-odd
# addresses) — Graph itself accepts a nonexistent-but-well-formed mailbox with 202 and bounces it
# later via NDR, invisible to this API, so syntax is the one bad-recipient signal we can catch
# synchronously and deterministically.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class GraphNotConfigured(Exception):
    """MS_CLIENT_ID/MS_CLIENT_SECRET are unset — the Azure AD app registration is missing."""


class GraphSendFailed(Exception):
    """Unclassified send failure — not auth, not a recognized bad-recipient shape, not a
    recognized transient shape. Treated as permanent (no automatic retry) by the caller."""


class GraphAuthError(GraphSendFailed):
    """401/403 from Graph, or the refresh_token itself no longer works. Permanent until a human
    re-completes the OAuth consent flow — never worth retrying automatically."""


class GraphBadRecipientError(GraphSendFailed):
    """The recipient address itself is the problem (malformed, or Graph rejected it as invalid).
    Permanent for that address only — every other recipient is unaffected."""


class GraphTransientError(GraphSendFailed):
    """429 / 5xx / network-level failure — worth a bounded number of retries with backoff."""


def is_configured() -> bool:
    return bool(CLIENT_ID and CLIENT_SECRET)


def is_syntactically_valid_email(address: str) -> bool:
    return bool(_EMAIL_RE.match((address or "").strip()))


def _classify_send_error(status_code: int, body_text: str) -> GraphSendFailed:
    lowered = body_text.lower()
    if status_code in (401, 403) or "invalidauthenticationtoken" in lowered or "unauthorized" in lowered:
        return GraphAuthError(f"Graph auth error ({status_code}): {body_text[:300]}")
    if status_code == 400 and "recipient" in lowered:
        return GraphBadRecipientError(f"Graph rejected recipient ({status_code}): {body_text[:300]}")
    if status_code == 429 or status_code >= 500:
        return GraphTransientError(f"Graph transient error ({status_code}): {body_text[:300]}")
    return GraphSendFailed(f"Graph send failed ({status_code}): {body_text[:300]}")


def oauth_start_url(state: Optional[str] = None) -> str:
    if not is_configured():
        raise GraphNotConfigured("MS_CLIENT_ID / MS_CLIENT_SECRET are not set")
    params = {
        "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code",
        "scope": SCOPE, "response_mode": "query",
    }
    if state:
        params["state"] = state
    return AUTH_URL + "?" + httpx.QueryParams(params).__str__()


async def exchange_code_for_refresh_token(code: str) -> str:
    if not is_configured():
        raise GraphNotConfigured("MS_CLIENT_ID / MS_CLIENT_SECRET are not set")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(TOKEN_URL, data={
            "code": code, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI, "grant_type": "authorization_code", "scope": SCOPE,
        })
    if r.status_code != 200:
        raise GraphSendFailed(f"token exchange failed ({r.status_code}): {r.text[:300]}")
    refresh_token = r.json().get("refresh_token")
    if not refresh_token:
        raise GraphSendFailed("Microsoft did not return a refresh_token — offline_access scope may be missing")
    return refresh_token


async def _refresh_access_token(refresh_token: str) -> str:
    if not is_configured():
        raise GraphNotConfigured("MS_CLIENT_ID / MS_CLIENT_SECRET are not set")
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(TOKEN_URL, data={
                "refresh_token": refresh_token, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
                "grant_type": "refresh_token", "scope": SCOPE,
            })
    except httpx.HTTPError as e:
        raise GraphTransientError(f"access-token refresh network error: {e}") from e
    if r.status_code != 200:
        # A dead/revoked refresh_token is the overwhelmingly common cause here (invalid_grant) —
        # permanent until a human re-completes GET /oauth/graph/start, never worth retrying.
        raise GraphAuthError(f"access-token refresh failed ({r.status_code}): {r.text[:300]}")
    access_token = r.json().get("access_token")
    if not access_token:
        raise GraphAuthError("token refresh response carried no access_token")
    return access_token


async def send_email(*, refresh_token: str, to: List[str], subject: str, body_markdown: str) -> None:
    """Single Graph call, every recipient in one toRecipients list. Kept for callers (and the
    existing test) that want "just send it" semantics with no per-recipient isolation — the real
    /send flow uses send_to_each instead, precisely because ONE bad address here fails delivery
    to everyone in the list (Graph has no partial-success response for a multi-recipient send)."""
    if not is_configured():
        raise GraphNotConfigured("MS_CLIENT_ID / MS_CLIENT_SECRET are not set")
    access_token = await _refresh_access_token(refresh_token)
    payload = {
        "message": {
            "subject": subject,
            "body": {"contentType": "Text", "content": body_markdown},
            "toRecipients": [{"emailAddress": {"address": addr}} for addr in to],
        }
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(SEND_URL, headers={"Authorization": f"Bearer {access_token}"}, json=payload)
    if r.status_code >= 300:
        raise _classify_send_error(r.status_code, r.text)


async def _send_one(access_token: str, to: str, subject: str, html_body: str) -> None:
    payload = {
        "message": {
            "subject": subject,
            "body": {"contentType": "HTML", "content": html_body},
            "toRecipients": [{"emailAddress": {"address": to}}],
        }
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(SEND_URL, headers={"Authorization": f"Bearer {access_token}"}, json=payload)
    except httpx.HTTPError as e:
        raise GraphTransientError(f"Graph send network error: {e}") from e
    if r.status_code >= 300:
        raise _classify_send_error(r.status_code, r.text)


class RecipientSendResult:
    __slots__ = ("email", "ok", "error")

    def __init__(self, email: str, ok: bool, error: Optional[GraphSendFailed] = None):
        self.email = email
        self.ok = ok
        self.error = error


async def send_to_each(*, refresh_token: str, recipients: List[str], subject: str, html_body: str) -> Dict[str, RecipientSendResult]:
    """Sends individually to each recipient — see module docstring for why. Refreshes the access
    token exactly once up front: if THAT fails, every recipient is reported as the same
    GraphAuthError without attempting any Graph calls (a dead refresh_token can't possibly work
    for recipient 2 just because it failed for recipient 1)."""
    if not is_configured():
        raise GraphNotConfigured("MS_CLIENT_ID / MS_CLIENT_SECRET are not set")

    results: Dict[str, RecipientSendResult] = {}
    try:
        access_token = await _refresh_access_token(refresh_token)
    except GraphSendFailed as e:
        return {email: RecipientSendResult(email, ok=False, error=e) for email in recipients}

    auth_broke_mid_loop: Optional[GraphAuthError] = None
    for email in recipients:
        if auth_broke_mid_loop is not None:
            # Short-circuit: an auth failure means the token is bad for every subsequent
            # recipient too — burning one Graph call per remaining recipient to confirm that
            # again would only add noise, not information.
            results[email] = RecipientSendResult(email, ok=False, error=auth_broke_mid_loop)
            continue
        if not is_syntactically_valid_email(email):
            results[email] = RecipientSendResult(
                email, ok=False, error=GraphBadRecipientError(f"'{email}' is not a syntactically valid email address"),
            )
            continue
        try:
            await _send_one(access_token, email, subject, html_body)
            results[email] = RecipientSendResult(email, ok=True)
        except GraphAuthError as e:
            auth_broke_mid_loop = e
            results[email] = RecipientSendResult(email, ok=False, error=e)
        except GraphSendFailed as e:
            results[email] = RecipientSendResult(email, ok=False, error=e)
    return results
