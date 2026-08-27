"""Google Calendar API (OAuth) — the ``events.list`` twin of this package's ICS path.

Root cause this exists for: a plain ICS feed subscription (what ``service.py``/``adapters.py``
already do — ``fetch_ics`` + ``parse_ics``) is what Google's own "Secret address in iCal format"
export deliberately omits attendee names/emails from (a privacy property of THAT feed format, not
a parsing bug — ``service.py``'s ``_attendees()`` correctly extracts ``ATTENDEE`` lines whenever
they ARE present; see ``tests/test_calendar_sync.py``). Google's REST Calendar API, reached over
OAuth, returns each event's real attendee list. This module authenticates that way and maps the
response into the SAME ``{"events": [PlannedEvent], "cancelled_uids": [...]}`` shape ``parse_ics``
produces, so ``sync_user`` (service.py) needs no changes to consume either source — the ICS path
is UNCHANGED and stays the only option for non-Google calendars (Outlook/other providers have no
Google OAuth to speak of); this is an ADDITIONAL source, not a replacement.

OAuth shape mirrors ``custom-backend/email-sender/app/gmail_client.py`` (same provider, same
start-URL/code-exchange/refresh-token flow) — different scope (calendar read, not gmail send) and
an events-fetch instead of a send. One deployment-wide credential (no per-user consent — matches
how ``gmail_client``'s ``OAuthCredential`` has no ``user_id`` either): the one-time browser
consent is a human, once, not a per-request concern.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from ..collector.meeting_link import find_meeting_link
from .service import DEFAULT_HORIZON_DAYS, DEFAULT_LOOKBACK_S

CLIENT_ID = os.environ.get("GOOGLE_CALENDAR_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET", "")
REDIRECT_URI = os.environ.get(
    "GOOGLE_CALENDAR_REDIRECT_URI", "http://localhost:18080/oauth/google-calendar/callback"
)
SCOPE = "https://www.googleapis.com/auth/calendar.readonly"

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


class GoogleCalendarNotConfigured(Exception):
    """GOOGLE_CALENDAR_CLIENT_ID/GOOGLE_CALENDAR_CLIENT_SECRET are unset — the OAuth app
    registration is missing (Google Cloud Console step not done yet)."""


class GoogleCalendarFetchFailed(Exception):
    pass


def is_configured() -> bool:
    return bool(CLIENT_ID and CLIENT_SECRET)


def oauth_start_url(state: Optional[str] = None) -> str:
    if not is_configured():
        raise GoogleCalendarNotConfigured(
            "GOOGLE_CALENDAR_CLIENT_ID / GOOGLE_CALENDAR_CLIENT_SECRET are not set"
        )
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
    keeps this module a pure OAuth/HTTP client, easy to unit test — mirrors gmail_client.py)."""
    if not is_configured():
        raise GoogleCalendarNotConfigured(
            "GOOGLE_CALENDAR_CLIENT_ID / GOOGLE_CALENDAR_CLIENT_SECRET are not set"
        )
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(TOKEN_URL, data={
            "code": code, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI, "grant_type": "authorization_code",
        })
    if r.status_code != 200:
        raise GoogleCalendarFetchFailed(f"token exchange failed ({r.status_code}): {r.text[:300]}")
    body = r.json()
    refresh_token = body.get("refresh_token")
    if not refresh_token:
        raise GoogleCalendarFetchFailed(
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
        raise GoogleCalendarFetchFailed(f"access-token refresh failed ({r.status_code}): {r.text[:300]}")
    access_token = r.json().get("access_token")
    if not access_token:
        raise GoogleCalendarFetchFailed("token refresh response carried no access_token")
    return access_token


def _map_attendees(raw: Optional[list]) -> list[dict]:
    """Mirrors service.py's ``_attendees()`` contract exactly ([{email, name?, partstat?}],
    emails lowercased, room/resource attendees dropped, deduped) so ``sync_user`` treats a
    Google-API-sourced attendee list identically to an ICS-sourced one."""
    out: list[dict] = []
    seen: set[str] = set()
    for a in raw or []:
        if not isinstance(a, dict) or a.get("resource"):
            continue
        email = str(a.get("email") or "").strip().lower()
        if "@" not in email or email in seen:
            continue
        seen.add(email)
        entry: dict = {"email": email}
        name = (a.get("displayName") or "").strip()
        if name and name.lower() != email:
            entry["name"] = name
        status = a.get("responseStatus")
        if status:
            entry["partstat"] = str(status).lower()
        out.append(entry)
    return out


def _event_start(ev: dict) -> Optional[datetime]:
    start = ev.get("start") or {}
    raw = start.get("dateTime") or start.get("date")
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def fetch_events(
    refresh_token: str, *, now: Optional[datetime] = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS, lookback_s: float = DEFAULT_LOOKBACK_S,
) -> tuple[Optional[dict], Optional[str]]:
    """``(parsed, error)`` — ``parsed`` has the SAME ``{"events": [...], "cancelled_uids": [...]}``
    shape ``parse_ics`` returns, so ``sync_user`` needs no changes to consume it either way.
    Google's ``singleEvents=true`` expands recurring events server-side — no manual RRULE walk
    needed here (unlike the ICS path's ``_next_occurrence``). ``showDeleted=true`` is required to
    even SEE cancelled occurrences in the window (Google excludes them from ``items`` otherwise),
    which is how cancellations get detected — mirrors the ICS path's ``STATUS:CANCELLED`` check."""
    if not is_configured():
        return None, "Google Calendar OAuth is not configured"
    moment = now or datetime.now(timezone.utc)
    time_min = (moment - timedelta(seconds=lookback_s)).isoformat()
    time_max = (moment + timedelta(days=horizon_days)).isoformat()

    try:
        access_token = await _refresh_access_token(refresh_token)
    except GoogleCalendarFetchFailed as e:
        return None, str(e)

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(
                EVENTS_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "timeMin": time_min, "timeMax": time_max, "singleEvents": "true",
                    "orderBy": "startTime", "showDeleted": "true", "maxResults": "250",
                },
            )
    except Exception as e:  # noqa: BLE001 — network-level failure, not a parse error
        return None, f"couldn't reach the Google Calendar API: {e}"
    if r.status_code != 200:
        return None, f"Google Calendar API answered HTTP {r.status_code}: {r.text[:300]}"

    events: list[dict] = []
    cancelled: list[str] = []
    for ev in (r.json().get("items") or []):
        uid = ev.get("id")
        if not uid:
            continue
        if ev.get("status") == "cancelled":
            cancelled.append(uid)
            continue
        occurrence = _event_start(ev)
        if occurrence is None:
            continue
        # hangoutLink is Google's own direct conference field (richer than ICS's
        # X-GOOGLE-CONFERENCE free-text scan); LOCATION/DESCRIPTION remain the fallback for
        # Zoom/Teams links pasted into a Google-hosted event, same cascade as parse_ics.
        link = find_meeting_link(ev.get("hangoutLink") or "")
        if link is None:
            for source in (ev.get("location") or "", ev.get("description") or ""):
                link = find_meeting_link(source)
                if link:
                    break
        platform, native_id, url = link if link else (None, None, None)
        events.append({
            "uid": uid,
            "title": (ev.get("summary") or "").strip() or None,
            "scheduled_at": occurrence.isoformat(),
            "platform": platform,
            "native_meeting_id": native_id,
            "meeting_url": url,
            "attendees": _map_attendees(ev.get("attendees")),
        })
    return {"events": events, "cancelled_uids": cancelled}, None
