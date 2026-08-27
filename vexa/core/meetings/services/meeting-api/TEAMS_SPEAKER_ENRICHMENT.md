# Teams Speaker Diarization via Microsoft Graph

## Overview

Post-meeting enrichment of Teams transcript segments with authoritative speaker names from Microsoft Graph API. Replaces potentially incomplete DOM-extracted speaker names with official names from the transcript.

## Changes Made

### 1. NextAuth Configuration
**File**: `clients/terminal/src/app/api/auth/[...nextauth]/authOptions.ts`

Added Graph API scope to the Microsoft OAuth provider:
```typescript
AzureADProvider({
  // ... existing config ...
  authorization: {
    params: {
      prompt: "select_account",
      scope: "openid profile email offline_access Calls.ReadTranscripts",
    },
  },
})
```

This requests the `Calls.ReadTranscripts` scope when users sign in with Microsoft, allowing the application to read Teams transcripts post-meeting.

### 2. Teams Graph Client
**File**: `core/meetings/services/meeting-api/src/meeting_api/collector/teams_graph.py`

Core API functions:
- `fetch_teams_transcript(access_token, chat_id)` — Fetch the latest transcript for a meeting
- `extract_speaker_names_from_transcript(transcript)` — Parse official speaker names
- `enrich_segments_with_graph(segments, access_token, chat_id)` — Match and enrich segments in-place

### 3. Credential Store
**File**: `core/meetings/services/meeting-api/src/meeting_api/collector/teams_credential_store.py`

Stores Microsoft Graph access tokens in the existing `platform_settings` table:
- `get_access_token(session_factory)` — Retrieve stored token
- `store_access_token(session_factory, token)` — Store token (called by auth flow)

### 4. Enrichment Integration
**File**: `core/meetings/services/meeting-api/src/meeting_api/collector/teams_enrichment.py`

Post-meeting enrichment orchestrator:
- `enrich_meeting_segments(session_factory, meeting_id, platform, native_meeting_id)` — Main entry point
  - Retrieves access token from credential store
  - Fetches official transcript from Graph
  - Updates segments in DB with official speaker names
  - Logs enrichment statistics

### 5. Unit Tests
**File**: `core/meetings/services/meeting-api/tests/test_teams_graph_enrichment.py`

Tests for:
- Speaker name extraction from transcript metadata
- Speaker matching logic (exact, case-insensitive, substring)
- Edge cases (empty transcripts, malformed data)

## Integration Points

### 1. Lifecycle Hook (Still Needed)

Wire `enrich_meeting_segments()` to be called when Teams meetings complete.

**Location**: `core/meetings/services/meeting-api/src/meeting_api/lifecycle/receiver.py` or `collector/app.py`

**Implementation Pattern**:
```python
from meeting_api.collector.teams_enrichment import enrich_meeting_segments

# When meeting transitions to COMPLETED state:
await enrich_meeting_segments(
    session_factory=db_session_factory,
    meeting_id=record.meeting_id,
    platform=record.platform,
    native_meeting_id=record.native_id,
)
```

### 2. Token Refresh (Recommended)

Currently, tokens are stored as-is. For production, implement token refresh:

```python
from meeting_api.collector.teams_credential_store import store_access_token

# After calling Microsoft's token endpoint:
access_token = await refresh_ms_token(refresh_token)
await store_access_token(session_factory, access_token)
```

This can be triggered:
- On-demand when a token is accessed
- Scheduled refresh (e.g., hourly)
- When Graph API returns 401

## Deployment

### 1. Database Setup

The `platform_settings` table already exists (used for Google Calendar tokens). No migration needed.

### 2. Azure AD Configuration

**Requirements**:
- Microsoft app registration (already exists per your note)
- Permission: `Calls.ReadTranscripts` (for user-delegated) OR `CallTranscripts.Read.All` (for app)
- Azure admin consent required

**Verification**:
```bash
az graph query --query "chats/{chatId}/transcripts"
```

### 3. Environment Variables

No new env vars required. Uses existing:
- `MICROSOFT_CLIENT_ID`
- `MICROSOFT_CLIENT_SECRET`
- `MICROSOFT_TENANT_ID`

## How It Works

### Flow Diagram
```
1. User signs in with Microsoft
   ↓
2. NextAuth requests "Calls.ReadTranscripts" scope
   ↓
3. Access token returned to meeting-api, stored in platform_settings
   ↓
4. Teams meeting completes
   ↓
5. Lifecycle event → enrich_meeting_segments() called
   ↓
6. Fetch token from platform_settings
   ↓
7. Call Graph API: GET /chats/{meetingId}/transcripts
   ↓
8. Extract official speaker names
   ↓
9. Match DOM-extracted names with official names
   ↓
10. Update segments in DB with matched names
    ↓
11. Log enrichment count
```

### Speaker Matching Algorithm

Segments are matched against official names in order of confidence:

1. **Exact match**: `"Rahul" == "Rahul Sharma"` → No match (strict)
2. **Case-insensitive**: `"rahul sharma" == "Rahul Sharma"` → Match
3. **Substring**: `"rahul" in "Rahul Sharma"` → Match (last resort)

Only update segments when a confident match is found; conservative approach avoids false positives.

## Testing

### Unit Tests
```bash
pytest core/meetings/services/meeting-api/tests/test_teams_graph_enrichment.py -v
```

### Integration Test
1. Deploy with updated NextAuth config
2. Run a Teams meeting with the bot
3. Query DB after meeting completes:
   ```sql
   SELECT DISTINCT speaker FROM transcriptions
   WHERE meeting_id = ? ORDER BY speaker;
   ```
4. Verify speakers are enriched (e.g., "Rahul" → "Rahul Sharma")

## Error Handling

All failures are graceful:
- **No token**: Enrichment skipped, segments unchanged
- **Graph API 401**: Token expired, logged, segments unchanged
- **Graph API 404**: Transcript not yet available, logged, retried next meeting
- **Graph API 5xx**: Server error, logged, segments unchanged
- **Network error**: Logged, segments unchanged

Enrichment failures NEVER block the meeting flow.

## Limitations

1. **Transcript delay**: Graph API may take a few seconds to make transcripts available
   - Solution: Implement retry with backoff

2. **Matching confidence**: Current string matching is conservative (avoids false matches)
   - Future: Use speaker ID from metadata if available

3. **Single token**: Currently uses one shared token per deployment
   - Future: Per-user tokens if multi-tenant support needed

## Future Enhancements

- [ ] Automatic token refresh on 401
- [ ] Retry logic for unavailable transcripts
- [ ] Extract participant emails/metadata in addition to names
- [ ] Support other platforms (Zoom, Google Meet)
- [ ] Batch enrichment job for historical meetings
- [ ] Metrics/observability dashboard

## Security Notes

- Tokens are stored in `platform_settings` JSONB (same as Google Calendar)
- Tokens marked SECRET in code comments
- No logging of token values
- Graph API read-only scope (`Calls.ReadTranscripts`)
- No write permissions on Teams data

## Support

### Debugging

**Check token exists**:
```sql
SELECT value FROM platform_settings WHERE key = 'teams_graph_oauth';
```

**Check enrichment ran**:
```sql
SELECT speaker, COUNT(*) FROM transcriptions
WHERE meeting_id = ? GROUP BY speaker ORDER BY speaker;
```

**Check logs**:
```bash
# Look for "Teams enrichment" or "Enriched N segments"
grep -r "Enriched\|enrichment" /var/log/meeting-api/
```

### Common Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| "No Graph token" log | User never signed in with Microsoft | Request user to re-authenticate |
| "token invalid or expired" | Token TTL expired (typically 1 hour) | Implement token refresh |
| "No transcripts found" | Transcript not yet available in Graph | Graph takes 5-10s; retry works |
| No speaker updates in DB | Matching too strict (no substring matches) | Check actual speaker names in logs |

---

**Status**: Implementation complete. Ready for lifecycle hook wiring and testing.
