# Custom-Backend: Development Handbook for Claude Code

## Project Overview

**custom-backend** is a collection of independent FastAPI microservices that extend the Vexa meeting application with features that don't exist in Vexa's core codebase.

- **Relationship to Vexa**: Vexa (`../vexa/`) is the primary meeting platform. Custom-backend provides supplementary services that integrate with Vexa via webhooks, Graph API, and direct service calls.
- **Frontend**: Reuses Vexa's existing frontend (`vexa/clients/terminal`) — no separate UI layer.
- **Architecture**: Seven independently runnable services (each its own port, process, Docker container) rather than one monolithic app. Each service has its own `requirements.txt`, Docker setup, and deployment unit.

## Service Architecture & Ports

| Service | Port | Purpose | Status |
|---------|------|---------|--------|
| `auth` | 9101 | User registration, login, token refresh, password reset | Built ✓ |
| `projects` | 9102 | Project management | Scaffold |
| `identity-resolution` | 9103 | User identity matching | Scaffold |
| `notes-generation` | 9104 | Meeting notes generation from transcripts (Ollama-based) | In progress |
| `email-sender` | 9105 | Sending generated notes to meeting attendees (SMTP) | In progress |
| `teams-chat-connector` | 9106 | Teams chat integration | Stubbed (blocked on Azure AD) |
| `knowledge-base` | 9107 | LLM-backed document/knowledge retrieval | In progress |
| `knowledge-graph` | 9108 | Entity extraction and knowledge graph storage | In progress |

**Port selection rationale**: Chosen to avoid conflict with Vexa's ports (3000, 5458, 8083, 9000-9001, 13000, 18056-18100).

## Critical Implementation Details

### Notes Generation (`notes-generation/`)
- **Trigger**: Listens for `meeting.completed` webhook event from Vexa's lifecycle callbacks
- **Transcript Source**: Fetches meeting transcripts via Microsoft Graph API (`/transcripts/{meetingId}`) with fallback to local database when Graph API unavailable
- **LLM**: Ollama-based local model (configured via `OLLAMA_URL`, default: `http://host.docker.internal:11434`)
- **Database**: Stores generated notes in local PostgreSQL
- **Admin Endpoint**: `POST /api/admin/regenerate-all-notes` regenerates notes for meetings with transcription but no notes
- **Webhook Signature**: Uses HMAC-SHA256 verification (shared secret from Vexa's `PUT /user/webhook`)

### Email Sender (`email-sender/`)
- **Trigger**: Can be called directly via `POST /send/{meetingId}` or via webhook from notes-generation
- **Email Method**: SMTP (Teams/organizer side) or Gmail API (Google Meet side)
- **SMTP Config**: Uses generic mailbox credentials (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_ADDRESS`) — NOT per-user OAuth
- **Attendee Fetching**: Calls Microsoft Graph API to fetch meeting attendees
- **Status Tracking**: Maintains `SendLog` and `RecipientOutcome` tables for retry/audit trail
- **API Endpoints**: 
  - `GET /status/{meeting_id}` — Returns email status (not_sent, sent, partially_sent, failed)
  - `POST /send/{meeting_id}` — Triggers email sending
  - `POST /retry/{meeting_id}` — Retries failed sends
- **CORS**: Enabled to allow requests from frontend at localhost:13000

### Speaker Diarization (Teams Meetings)
- **Status**: Tenant-level policy is enabled; implementation being debugged
- **Graph API Endpoint**: `/transcripts/{transcriptId}` should include speaker identification
- **Required**: `$select` parameter must include speaker fields (speakerId, speaker, etc.)
- **Issue**: Speaker data not currently appearing in transcript output — verify Graph API query includes speaker selection

## Key Files & Directories

```
custom-backend/
├── auth/                      # Auth service (fully built)
├── email-sender/              # Email sending service
│   ├── app/main.py           # FastAPI app, CORS config, endpoints
│   ├── docker-compose.yml     # Database + service setup
│   ├── app/smtp_client.py     # SMTP email sending logic
│   ├── app/meeting_client.py  # Graph API calls for attendees
│   └── requirements.txt
├── notes-generation/          # Notes generation service
│   ├── app/main.py           # FastAPI app, webhook handler, admin endpoint
│   ├── docker-compose.yml     # Database + service setup
│   ├── app/meeting_client.py  # Transcript fetching (Graph API + DB fallback)
│   ├── app/ollama_client.py   # LLM integration
│   └── requirements.txt
├── knowledge-graph/           # Knowledge graph service (updates in progress)
│   ├── app/extraction.py      # Entity extraction logic
│   ├── app/meeting_client.py  # Transcript access for knowledge graph
│   └── tests/test_knowledge_graph.py
├── knowledge-base/            # LLM-backed knowledge retrieval
├── projects/                  # Project management
├── teams-chat-connector/      # Teams chat (stubbed)
└── README.md
```

## Important Development Rules

### DO NOT
- **Modify Vexa code** unless explicitly fixing integration bugs. Custom-backend should integrate WITH Vexa, not modify it.
- **Rebuild working functionality unnecessarily**. If a service is running and tests pass, don't re-implement.
- **Assume GitHub is up to date**. The LOCAL project directory is the source of truth. Many features may exist only in uncommitted local changes.
- **Discard uncommitted changes** via `git reset --hard`, `git checkout .`, or similar. Those changes represent current work.
- **Commit/push changes** unless explicitly asked. The project uses manual commit discipline to track what was done where.

### DO
- **Read PROJECT_STATUS.md** at the start of a new session to understand current work state.
- **Check git status** and inspect actual code before making changes.
- **Verify Graph API configuration** for speaker diarization before assuming it's broken.
- **Use database fallback** in transcript-fetching code when Graph API fails (already implemented in notes-generation).
- **Test locally first** — run the service in Docker or directly with uvicorn before declaring work done.

## Running Services Locally

### Single Service
```bash
cd custom-backend/<service>
pip install -r requirements.txt
uvicorn app.main:app --reload --port <port>
# Test: curl http://localhost:<port>/health
```

### Full Stack (Docker Compose)
Each service has its own `docker-compose.yml`:
```bash
cd custom-backend/notes-generation
docker-compose up -d
# Or for email-sender:
cd custom-backend/email-sender
docker-compose up -d
```

### Integration Testing
- Notes generation triggers on webhook: `POST http://localhost:9104/webhooks/meeting-completed` (with HMAC signature)
- Email sending: `POST http://localhost:9105/send/{meetingId}` (fetches notes, gets attendees, sends)
- Status check: `GET http://localhost:9105/status/{meetingId}`

## Key Integrations

### Microsoft Graph API
- **Endpoints used**:
  - `/me/onlineMeetings/{meetingId}` — Meeting details
  - `/me/onlineMeetings/{meetingId}/transcripts` — List transcripts
  - `/me/onlineMeetings/{meetingId}/transcripts/{transcriptId}/content` — Transcript content (needs speaker selection)
  - `/me/onlineMeetings/{meetingId}/attendees` — Get meeting attendees for email sending
- **Auth**: Client credentials flow (not per-user OAuth)
- **Tenant Policy**: Must be enabled for transcription access

### Vexa Integration Points
- **Webhook callback**: Meeting completion triggers notes generation
- **Frontend**: Terminal UI displays notes and email status
- **Consent service**: Tracks user consent for email sending

### Ollama/LLM
- **Model**: Configurable via `OLLAMA_MODEL` env var (default: `llama3.1`)
- **Endpoint**: `OLLAMA_URL` (default: `http://host.docker.internal:11434`)
- **Note generation prompt**: Custom prompt in `ollama_client.py`

## Session Handover Protocol

When continuing work across sessions:

1. **Start with documentation**: Read CLAUDE.md (this file) and PROJECT_STATUS.md
2. **Check current state**: Run `git status` to see uncommitted work
3. **Inspect code**: Don't assume — read the actual implementation before making changes
4. **Update PROJECT_STATUS.md**: Before ending session, update it with:
   - What was completed/changed
   - What's blocked or in progress
   - Next steps for the next session
5. **Do NOT push to GitHub** unless explicitly asked

## Environment Variables (Critical)

### notes-generation
- `OLLAMA_URL` — Ollama endpoint (default: `http://host.docker.internal:11434`)
- `OLLAMA_MODEL` — Model name (default: `llama3.1`)
- `MEETING_API_URL` — Vexa meeting-api endpoint
- `DATABASE_URL` — Notes database connection
- `WEBHOOK_SECRET` — Shared secret for signature verification

### email-sender
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_ADDRESS` — SMTP credentials
- `DATABASE_URL` — Email audit database
- `EMAIL_SENDER_URL` — Self-reference for internal calls (notes-generation uses this)
- `ADMIN_NOTIFY_EMAIL` — Where to send failure alerts

### Frontend Integration
- `EMAIL_SENDER_URL` environment in terminal's proxy endpoints should point to email-sender service
- Terminal API routes proxy to email-sender (avoiding CORS issues)

## Debugging Common Issues

| Issue | Diagnosis | Fix |
|-------|-----------|-----|
| Notes not generating | Check webhook signature, Ollama running? | Verify `WEBHOOK_SECRET`, `OLLAMA_URL`, database connectivity |
| Graph API 403 | Tenant policy not enabled or consent missing | Check Azure AD app registration, consent service status |
| Email not sending | Database connection, SMTP credentials, attendee fetch | Check `DATABASE_URL`, SMTP env vars, Graph API token |
| Speaker diarization missing | Graph API not requesting speaker fields | Add speaker to `$select` parameter in transcript endpoint call |
| Transcript inaccessible | Graph API failing, fallback not working | Verify database has transcription data, check database URL |

## Testing Checklist Before Declaring Work Done
- [ ] Service starts without errors (`/health` returns 200)
- [ ] Database migrations run automatically
- [ ] Key endpoints respond with correct status codes
- [ ] Integration with adjacent services works (Graph API calls, email sending)
- [ ] No untracked secrets in committed code
- [ ] Dockerfile builds and runs (if changes made to services)
- [ ] PROJECT_STATUS.md updated with current state
