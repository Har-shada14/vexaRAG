# Teams Speaker Enrichment — Integration Complete

## What's Wired

**Lifecycle Hook** (integrated in `app.py`):
- When a Teams meeting transitions to COMPLETED state
- Calls `speaker_enricher(session_factory, meeting_id, platform, native_meeting_id)`
- Extracts official speaker names from Teams transcript content
- Updates segments in DB with exact/case-insensitive matches
- Logs success/failure

**Changes Made**:
1. `app.py:_mount_lifecycle()` — Added enrichment call after transcript finalization
2. `app.py:create_app()` — Added `speaker_enricher` and `session_factory` parameters
3. `teams_graph.py` — Parses transcript content for speaker names (pattern: `"Name: [timestamp]"`)
4. `teams_credential_store.py` — Stores/retrieves Graph token from `platform_settings`
5. `teams_enrichment.py` — Main enrichment orchestrator
6. `clients/terminal/authOptions.ts` — Added `Calls.ReadTranscripts` scope to OAuth
7. Tests — Unit + integration test coverage

## How to Wire in Production

In your P3 composition root (wherever you call `meeting_api.create_app`):

```python
from meeting_api.collector.teams_enrichment import enrich_meeting_segments
from meeting_api.collector.teams_credential_store import get_access_token

# Pass to create_app:
app = meeting_api.create_app(
    # ... existing parameters ...
    speaker_enricher=enrich_meeting_segments,
    session_factory=your_async_session_factory,
)
```

That's it. The enrichment will run automatically when Teams meetings complete.

## Configuration Requirements

### 1. Microsoft Azure AD (Tenant Admin)
- Ensure app registration has `OnlineMeetingTranscript.Read.All` permission (or delegated `Calls.ReadTranscripts`)
- Admin consent granted
- Already done per your note

### 2. Teams Admin Settings
- Recording/Transcription enabled (Teams transcripts must be stored)
- Already enabled per your infrastructure

### 3. Token Storage
- NextAuth now requests `Calls.ReadTranscripts` scope
- Token automatically stored in `platform_settings` table on user login
- Existing infrastructure reused (same as Google Calendar tokens)

## Test Coverage

**Unit Tests**:
- `test_teams_graph_enrichment.py` — Speaker extraction, matching, edge cases
- `test_teams_enrichment_integration.py` — Lifecycle → enrichment path

Run tests:
```bash
pytest core/meetings/services/meeting-api/tests/test_teams_graph_enrichment.py -v
pytest core/meetings/services/meeting-api/tests/test_teams_enrichment_integration.py -v
```

## Verification Steps

1. **Enrichment runs**:
   - Check logs for `teams_speaker_enrichment_completed` or `teams_speaker_enrichment_failed`
   - Query DB: enriched segments should have official names

2. **Names reach UI**:
   - WS subscribers receive updated segments via existing `tc:meeting:{id}:mutable` channel
   - Dashboard renders official speaker names
   - No changes needed to UI (existing flow used)

3. **Database persistence**:
   - Segments table has `speaker` column updated with official names
   - Example: `"Rahul"` → `"Rahul Sharma"`

## Error Handling

All failures are graceful (non-blocking):
- **No token**: Skipped, segments unchanged
- **Graph API 404**: Transcript not yet available, skipped
- **Graph API 401**: Token expired, logged, segments unchanged
- **Network error**: Logged, segments unchanged
- **Parsing error**: Logged, segments unchanged

Enrichment never breaks the meeting flow — failures are logged for operators only.

## Remaining Admin Verification

Before shipping to real Teams meetings, verify:

1. **Graph API Access**:
   ```bash
   # Test token from platform_settings
   curl -H "Authorization: Bearer $TOKEN" \
     https://graph.microsoft.com/v1.0/chats/{meetingId}/transcripts
   ```
   Should return `{ "value": [...transcripts...] }`

2. **Transcript Availability**:
   - Run a Teams meeting with recording enabled
   - After meeting ends, wait 5-10 seconds for Graph to process
   - Verify transcript is available in Graph API

3. **Permission Level**:
   - If using delegated scope: Users must have signed in with Microsoft
   - If using app scope: Service principal token must have consent

4. **Tenant Policy Check**:
   - Verify no policies block Graph API access to transcripts
   - Some orgs have restrictive recording policies that may conflict

## What's NOT Changed

✅ Existing transcription pipeline — untouched  
✅ WhisperX transcription — untouched  
✅ Existing UI/WS flow — reused  
✅ Database schema — no migrations needed  
✅ Meeting lifecycle FSM — minimal hook only  

## Logs to Monitor

After wiring, watch for:
```
teams_speaker_enrichment_completed  → enrichment worked
teams_speaker_enrichment_failed     → Graph API error (see error field)
transcript_finalize_failed          → segments not ready yet (retry via db-writer)
```

## Performance Impact

- **Post-meeting only**: No live meeting impact
- **Async, non-blocking**: Doesn't delay WS traffic or callback response
- **Network**: One Graph API call per Teams meeting completion
- **DB**: One UPDATE per changed segment (typically 1-10 updates)

---

**Status**: Ready for production wiring. No further code changes needed for Teams speaker enrichment.
