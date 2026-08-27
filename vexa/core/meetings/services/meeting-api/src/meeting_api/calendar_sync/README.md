# calendar_sync — ICS feed / Google Calendar API → planned meetings

One concern: turn a user's calendar into PLANNED meeting rows (intent status `scheduled`,
`data.calendar_uid` provenance) so the Meetings surface shows what's coming and the auto-join
sweep sends the bot when each meeting starts. TWO sources, side by side:

- **ICS feed** (the original path) — the user pastes the secret-address ICS URL Google Calendar /
  Outlook already provide (`PUT /user/calendar`, identity domain). No OAuth. **Limitation**: a
  privacy-safe published ICS feed (Google's "Secret address in iCal format" being the one Vexa's
  own error messages point users at) structurally omits attendee names/emails — `_attendees()`
  correctly extracts them whenever the feed DOES carry `ATTENDEE` lines (see
  `tests/test_calendar_sync.py`), but for Google's own recommended feed type it usually won't.
- **Google Calendar API (OAuth)** (`google_calendar.py`) — a deployment-wide one-time browser
  consent (`GET /oauth/google-calendar/start` → Google → `/callback`, mirrors
  `custom-backend/email-sender`'s Gmail OAuth exactly) authorizes reading `events.list` directly,
  which DOES return each event's real attendee list. ADDITIONAL to ICS, never a replacement — ICS
  remains the only option for non-Google calendars (Outlook/other providers have no Google OAuth
  to speak of). The refresh token lives in the existing `platform_settings` table
  (`google_credential_store.py` — no new table/migration).

## Public surface
- `parse_ics(text, now, horizon_days=14)` → `{"events": [PlannedEvent], "cancelled_uids": […]}`
  (pure). **One event per UID — the next upcoming occurrence only** (a recurring meeting reuses one
  link; two active rows on one native id would violate `uq_meeting_active_user_platform_native`).
  Only events with a recognizable Meet/Zoom/Teams link import (`collector/meeting_link.py`).
- `google_calendar.fetch_events(refresh_token, now)` → the SAME `{"events": [...],
  "cancelled_uids": [...]}` shape (`singleEvents=true` does Google's own RRULE expansion — no
  manual walk needed here, unlike the ICS path's `_next_occurrence`).
- `sync_user(store, user_id, parsed, auto_join_default)` → upserts through the SAME planned-meeting
  store primitives `POST /meetings` uses (advisory-locked). Intent rows follow the feed; FSM rows
  are never touched; a manual plan on the same link is ADOPTED (uid stamped), not duplicated;
  vanished/cancelled UIDs retire their still-planned rows. Consumes EITHER source identically —
  it has no idea which one produced its input.
- `fetch_ics(url)` — **SSRF-pinned** (`webhooks/ssrf.build_pinned_transport`), 2 MB cap, no
  redirects. `fetch_configs(admin_api_url, secret)` — the internal discovery hop (ICS only).
- `run_user_sync` (ICS, per-user) / `run_google_sync` (Google OAuth, deployment-wide) — the two
  one-pass callers, kept as SIBLING functions rather than one branching function so the
  already-tested ICS path is never touched by the Google addition.

## Wiring (entrypoint)
`meeting_api.__main__._attach_background_loops` runs one sweep per `CALENDAR_SYNC_INTERVAL_S`
(default 300 s): ICS configs → per-user fetch+parse+sync (per-user try/except — one bad feed never
stalls the sweep), THEN — independently — checks `google_credential_store.get_refresh_token()` and
runs one `run_google_sync` pass (attributed to `CALENDAR_GOOGLE_SYNC_USER_ID`, default `1`) if a
credential is stored. Either source → WS frames per changed row → `cal:sync:{user_id}` redis stamp
(`last_sync`/`last_error`/counts, read back by the terminal's calendar popover). Unset
`ADMIN_API_URL`/`INTERNAL_API_SECRET` degrades only the ICS half (capability degrade, not
boot-fail); the Google half is independent of both.

## Google Calendar OAuth setup (one-time, per deployment)
1. Google Cloud Console → a project → "APIs & Services" → enable the **Google Calendar API**.
2. Create an OAuth **Web app** credential → gives you a **Client ID** and **Client Secret**. Add
   redirect URI `http://<meeting-api-host>:<port>/oauth/google-calendar/callback`.
3. Under "OAuth consent screen", add your own Google address as a **test user** (personal-account
   apps stay in "Testing" mode indefinitely for a single user — no Google review needed).
4. Set `GOOGLE_CALENDAR_CLIENT_ID` / `GOOGLE_CALENDAR_CLIENT_SECRET` / `GOOGLE_CALENDAR_REDIRECT_URI`
   in meeting-api's environment (never paste these into chat).
5. Open `GET /oauth/google-calendar/start` in your own browser, sign in, approve — you land on
   `/oauth/google-calendar/callback`, which exchanges the code and stores the refresh token in
   `platform_settings`. The token itself never appears in any API response or log.
6. The next `calendar-sync` sweep tick (or restart) picks it up automatically — no further action.

## Dependencies
`icalendar` + `python-dateutil` (both FINOS Category A), imported lazily. Depends on
`collector` (meeting_link + the planned-meeting store port) and `webhooks.ssrf` only. The Google
path adds `httpx` (already a dependency elsewhere in this service) — no new package.
