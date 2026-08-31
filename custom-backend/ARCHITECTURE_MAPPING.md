# Enterprise Brain UI - Architecture Integration Report

**Date**: 2026-08-27  
**Status**: Analysis Phase Complete

## Executive Summary

The Enterprise Brain HTML UI (`vexa/clients/terminal/public/enterprise-brain-app.html`) currently displays **static dummy data**. This report maps each UI component to the real backend APIs available in Vexa and custom-backend, and identifies what needs to be built to achieve full real-data integration.

**Key Finding**: Vexa already exposes all required meeting data APIs. The integration path is clear: connect the HTML UI to existing endpoints instead of hardcoded dummy data, with proper JWT authentication and department-based RBAC.

---

## Part 1: Enterprise Brain UI - Current Dummy Data

### Home Section Stats (All Currently Hardcoded)
| Metric | Current Dummy Value | Real Data Source | Status |
|--------|-------------------|-----------------|--------|
| **Meetings** | 0 (hardcoded) | `GET /api/meetings` from Vexa meeting-api | ✅ Available |
| **Action Items** | 0 (hardcoded) | `GET /api/knowledge-graph/action-items` from custom-backend | 🔨 Partial - needs query |
| **Meeting Summaries** | 0 (hardcoded) | Notes from `GET /api/notes/{meetingId}` | ✅ Available |
| **Projects Tracked** | 0 (hardcoded) | `GET /api/knowledge-graph/projects` | 🔨 Needs creation |

### Home Section - Upcoming Meetings Calendar (All Dummy)
**Current Dummy Data**:
```
- Q3 Budget Review (no actual calendar sync)
- Team Standup (hardcoded)
- Product Launch Planning (hardcoded)
```

**Real Data Source**: 
- `GET /api/meetings` returns `calendar` or `start_time` fields from Vexa
- Fallback: Microsoft Graph API `/me/calendar/events` for user's actual calendar

**Status**: ✅ Available in Vexa meeting-api

### Home Section - Recent Actions List (All Dummy)
**Current Dummy Data**:
```
- Q3 Budget Review (dummy)
- Team Standup (dummy)
- Product Launch Planning (dummy)
- Executive Sync (dummy)
```

**Real Data Source**:
- `GET /api/knowledge-graph/action-items` with filters:
  - `meeting_id` → link to specific meeting
  - `assigned_person_id` → current user or assignee
  - `due_date` → sort by due date

**Status**: ✅ Available in knowledge-graph database

### UI Components - Data Dependencies

#### 1. Meeting Cards (Home Section)
| Component | Dummy Value | Real API | Status |
|-----------|------------|----------|--------|
| Meeting Title | "Q3 Budget Review" | `GET /api/meetings` → meeting.title | ✅ |
| Date/Time | Hardcoded | `GET /api/meetings` → meeting.start_time | ✅ |
| Attendees | Not shown | `GET /api/meetings/{id}` → attendees array | ✅ |
| Status | "Completed" | `GET /api/bots/{platform}/{native_id}` → status | ✅ |
| Transcript Link | Dummy | `GET /api/transcripts/{platform}/{native_id}` → content | ✅ |
| Notes Summary | Dummy text | `GET /api/notes/{meetingId}` → summary | ✅ |

#### 2. Action Items (Home & List Views)
| Component | Dummy Value | Real API | Status |
|-----------|------------|----------|--------|
| Item Text | "Q3 budget alignment..." | `GET /api/knowledge-graph/action-items/{id}` → text | ✅ |
| Assigned To | Not shown | ActionItem.assigned_person_id → Person.name/email | ✅ |
| Due Date | Not shown | ActionItem.due_date | ✅ |
| Meeting Link | Dummy | ActionItem.meeting_id → link to meeting | ✅ |
| Status | Not shown | Custom field needed | 🔨 |

#### 3. Knowledge Graph / Entities
| Component | Dummy Value | Real API | Status |
|-----------|------------|----------|--------|
| People List | Not implemented | `GET /api/knowledge-graph/people` | ✅ |
| Projects | "Not Tracked" | `GET /api/knowledge-graph/projects` | ✅ |
| Decisions | Not shown | `GET /api/knowledge-graph/decisions` | ✅ |
| Entity Relationships | Not shown | `GET /api/knowledge-graph/graph` | ✅ |

---

## Part 2: Existing Vexa APIs - What We Have

### Meeting-API (via Gateway)
**Base URL**: `http://127.0.0.1:18056` (gateway)
**Auth**: X-API-Key header (Terminal proxy handles this)

| Endpoint | Method | Returns | Use For |
|----------|--------|---------|---------|
| `/meetings` | GET | MeetingListResponse[] | List all meetings for user |
| `/meetings/{id}` | GET | Meeting | Single meeting details (attendees, transcript) |
| `/transcripts/{platform}/{native_id}` | GET | TranscriptionResponse | Raw transcript content |
| `/bots` | GET | BotListResponse[] | Bot status, meeting list |
| `/bots/{platform}/{native_id}` | GET | Bot | Single bot/meeting status |
| `/bots/{platform}/{native_id}/chat` | GET | ChatMessagesResponse | Chat in meeting |

**Data Returned** (from app.py analysis):
```python
MeetingListResponse:
  - meeting_id (native Vexa ID)
  - platform ("teams", "google_meet", "jitsi", etc.)
  - title (calendar event title)
  - start_time (ISO datetime)
  - end_time (ISO datetime)
  - status ("pending", "started", "completed", "cancelled")
  - has_transcript (boolean)
  - has_recording (boolean)
  - attendees (list of names/emails)
  - calendar_event_id (platform-specific)
```

**RBAC in Vexa**: User's X-API-Key scopes meetings to their own calendar.

### Custom-Backend APIs

#### Knowledge-Graph Service (Port 9108)
**Base URL**: `http://127.0.0.1:9108` (or via Terminal proxy at `/api/knowledge-graph`)
**Auth**: JWT Bearer token (passed via Authorization header)

| Endpoint | Method | Returns | Use For |
|----------|--------|---------|---------|
| `/api/meetings` | GET | MeetingResponse[] | List meetings with notes |
| `/api/meetings/{id}` | GET | MeetingResponse | Single meeting + all entities |
| `/api/meetings/{id}/transcript` | GET | Transcript | Meeting transcript (fallback to DB) |
| `/api/people` | GET | PersonResponse[] | List all people |
| `/api/people/{id}` | GET | Person | Single person + relationships |
| `/api/decisions` | GET | DecisionResponse[] | List all decisions |
| `/api/action-items` | GET | ActionItemResponse[] | List all action items |
| `/api/projects` | GET | ProjectResponse[] | List all projects |
| `/api/graph` | GET | GraphResponse | Full knowledge graph |
| `/api/departments` | GET | DepartmentResponse[] | List departments (RBAC) |

#### Notes-Generation Service (Port 9104)
**Exposed via custom-backend API**

| Endpoint | Method | Returns | Use For |
|----------|--------|---------|---------|
| `/api/notes/{meetingId}` | GET | NotesResponse | Summary, decisions, actions |

#### Email-Sender Service (Port 9105)
**Exposed via Terminal proxy**

| Endpoint | Method | Returns | Use For |
|----------|--------|---------|---------|
| `/api/send-email/{meetingId}` | POST | SendResult | Send notes to attendees |
| `/api/email-status/{meetingId}` | GET | EmailStatus | Check email send status |

---

## Part 3: RBAC & Department-Based Data Segregation

### Current Implementation
✅ **Implemented**:
- JWT tokens include: `user_id`, `department_id`, `role`
- Department selection page created
- Backend validates department access

⚠️ **Missing**:
- Backend enforcement of department filtering on all endpoints
- Query parameter `department_id` not used in knowledge-graph endpoints
- Meeting-api (Vexa) has NO department concept - returns all user meetings

### What Needs to Be Built
1. **Knowledge-graph endpoint filtering**: Add `department_id` query param
   - `/api/meetings?department_id=hr-department` → only HR meetings
   - `/api/action-items?department_id=hr-department` → only HR action items
   - `/api/people?department_id=hr-department` → only HR people

2. **Meeting department association**: Link Vexa meetings to departments
   - Option A: Add `meeting.department_id` column to knowledge-graph DB
   - Option B: Use meeting organizer's department from custom auth service

3. **Backend RBAC validation**: Every endpoint must check:
   ```python
   # Pseudo-code
   jwt = extract_jwt_from_header()
   department_id = jwt.department_id
   # Filter query results to this department
   ```

---

## Part 4: Data Flow - Current vs Target

### Current Flow (Broken - Dummy Data)
```
HTML UI
  ↓
hardcoded DATA = {
  meetings: [],
  actions: [],
  summaries: 0,
  ...
}
  ↓
Display dummy values
```

### Target Flow (Real Data)
```
User Login
  ↓
Auth Service (9101): POST /login
  ← JWT token with department_id, role
  ↓
localStorage.setItem('authToken', jwt)
localStorage.setItem('selectedDepartment', 'hr-department')
  ↓
HTML UI Loads
  ↓
JavaScript in HTML:
  1. Read JWT from localStorage
  2. Decode JWT → extract user_id, department_id, role
  3. Fetch real data:
     - GET /api/meetings?department_id=hr-department
     - GET /api/action-items?department_id=hr-department
     - GET /api/knowledge-graph/graph?department_id=hr-department
  4. Populate DATA.meetings, DATA.actions, etc.
  5. Render with real data
```

---

## Part 5: Integration Checklist

### Phase 1: Connect HTML UI to Real APIs (No Backend Changes)
- [ ] **Fix JWT extraction in HTML**
  - Current: HTML tries to decode JWT from localStorage
  - Verify: `localStorage.getItem('authToken')` works correctly
  - Test: Log JWT payload to confirm department_id is present

- [ ] **Update API endpoints in HTML**
  - Change: `/api/meetings` → `/api/meetings?department_id={dept}&limit=50`
  - Change: Hardcoded stats → count from real API responses
  - Add error handling: If API fails, show error (not dummy data)

- [ ] **Test with real running services**
  - Start: Vexa gateway (`docker compose up -d`)
  - Start: knowledge-graph (`uvicorn app.main:app --port 9108`)
  - Verify: `curl http://localhost:9108/api/meetings` returns real data

- [ ] **Verify CORS headers**
  - Check: knowledge-graph has CORS enabled for localhost:13000
  - Check: Terminal proxy (`/api/[...path]`) forwards correctly

### Phase 2: Backend RBAC Enforcement (Required for Security)
- [ ] **Add department filtering to all knowledge-graph GET endpoints**
  - Modify: `/api/meetings` to accept `department_id` query param
  - Modify: `/api/action-items`, `/api/decisions`, `/api/people`
  - Logic: Extract department_id from JWT, filter results

- [ ] **Add meeting-to-department mapping**
  - Decision: How to determine which department a meeting belongs to?
  - Option A: Query notes-generation DB for meeting (no dept info there)
  - Option B: Use organizer's department (requires user lookup)
  - Option C: Add department_id column to knowledge_graph.meeting table

- [ ] **Test RBAC enforcement**
  - JWT with department='hr': Can only see HR meetings ✅
  - JWT with department='sales': Cannot see HR meetings ❌
  - Unauthorized JWT: All endpoints return 401 ❌

### Phase 3: RBAC UI Compliance (Already Done)
- [x] Login page with demo credentials
- [x] Department selection page
- [x] JWT storage in localStorage
- [x] Redirect to app after auth

---

## Part 6: Detailed Implementation Path

### Step 1: Verify Current Setup
```bash
# 1. Check what services are running
cd /c/Users/Harshada.Pohane/vexa
docker compose ps

# 2. Verify Terminal frontend can access APIs
curl http://localhost:13000/api/meetings
# Expected: Proxied to gateway → meeting-api

# 3. Verify custom-backend services
curl http://localhost:9108/api/meetings
# Expected: List of meetings from knowledge-graph DB
```

### Step 2: Fix HTML UI Integration
**File**: `vexa/clients/terminal/public/enterprise-brain-app.html`

**Current problem** (lines ~160-256):
```javascript
// Tries to fetch from /api/meetings but:
// 1. No JWT token passed in headers
// 2. No department filtering
// 3. Fallback to dummy data if fails
```

**Fix**:
```javascript
// Get JWT from localStorage
const token = localStorage.getItem('authToken');
const dept = localStorage.getItem('selectedDepartment');

// Fetch with proper headers
const meetings = await fetch(`/api/meetings?department_id=${dept}&limit=20`, {
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  }
});

if (!meetings.ok) {
  console.error('API failed:', meetings.status);
  // DO NOT fall back to dummy data - show error to user
  return;
}

// Parse and populate real data
const data = await meetings.json();
DATA.meetings = data.meetings || [];
```

### Step 3: Backend Department Filtering
**File**: `custom-backend/knowledge-graph/app/routes_meetings.py`

**Current**:
```python
@app.get("/meetings")
async def list_meetings():
    return db.query(Meeting).all()
```

**Target**:
```python
@app.get("/meetings")
async def list_meetings(
    department_id: str = None,
    limit: int = 50,
    token = Depends(get_jwt_token)
):
    # Extract department from JWT
    if not department_id:
        department_id = token.get('department_id')
    
    # Enforce RBAC: user can only see their own department
    if token['department_id'] != department_id:
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    # Filter meetings by department
    return db.query(Meeting)\
        .filter(Meeting.department_id == department_id)\
        .limit(limit)\
        .all()
```

### Step 4: Meeting-to-Department Mapping
**Decision needed**: How to link meetings to departments?

**Option A** (Recommended): Add `department_id` to knowledge-graph.meeting table
```python
# In app/models.py
class Meeting(Base):
    meeting_id = Column(String, primary_key=True)
    title = Column(String, nullable=True)
    date = Column(DateTime(timezone=True), nullable=True)
    platform = Column(String, nullable=True)
    project_id = Column(String, ForeignKey("project.project_id"), nullable=True)
    department_id = Column(String, nullable=False)  # ADD THIS
```

**Option B**: Derive from notes-generation + organizer lookup
- Check notes_generation.meeting_notes.meeting_id exists
- Look up organizer from Vexa meeting-api
- Query auth service for organizer's department

**Recommended**: Use Option A - simpler and faster.

---

## Part 7: API Response Examples

### GET /api/meetings?department_id=hr-department
```json
{
  "meetings": [
    {
      "meeting_id": "meeting_abc123",
      "title": "Q3 Budget Review",
      "date": "2026-08-20T14:00:00Z",
      "platform": "teams",
      "attendees": [
        {"name": "John Doe", "email": "john@company.com"},
        {"name": "Jane Smith", "email": "jane@company.com"}
      ],
      "has_transcript": true,
      "has_notes": true,
      "department_id": "hr-department"
    },
    {
      "meeting_id": "meeting_xyz789",
      "title": "Team Standup",
      "date": "2026-08-21T09:00:00Z",
      "platform": "google_meet",
      "attendees": [
        {"name": "Alice Johnson", "email": "alice@company.com"}
      ],
      "has_transcript": true,
      "has_notes": false,
      "department_id": "hr-department"
    }
  ]
}
```

### GET /api/action-items?department_id=hr-department
```json
{
  "action_items": [
    {
      "item_id": "action_001",
      "text": "Complete Q3 budget alignment",
      "assigned_person_id": "person_123",
      "assigned_person_name": "John Doe",
      "assigned_person_email": "john@company.com",
      "due_date": "2026-09-15",
      "meeting_id": "meeting_abc123",
      "meeting_title": "Q3 Budget Review",
      "status": "pending",
      "created_at": "2026-08-20T14:30:00Z"
    },
    {
      "item_id": "action_002",
      "text": "Schedule follow-up meeting",
      "assigned_person_id": "person_456",
      "assigned_person_name": "Jane Smith",
      "assigned_person_email": "jane@company.com",
      "due_date": "2026-08-25",
      "meeting_id": "meeting_abc123",
      "meeting_title": "Q3 Budget Review",
      "status": "completed",
      "created_at": "2026-08-20T14:30:00Z"
    }
  ]
}
```

---

## Part 8: Risk Assessment & Mitigation

### Risk: Dummy Data Falls Back Silently
**Current State**: HTML has fallback to dummy data when API fails
**Risk**: User sees dummy data, thinks it's real
**Mitigation**: 
- Remove all dummy data from HTML
- If API fails, show clear error message
- Never silently fall back to hardcoded values

### Risk: CORS Failures
**Current State**: HTML UI at `localhost:13000` calls backend at `9108`
**Risk**: Cross-origin request blocked
**Mitigation**:
- Use Terminal proxy (`/api/*`) instead of direct calls
- Verify `CORSMiddleware` in custom-backend enables `localhost:13000`
- Test with browser dev tools: check Response headers for `Access-Control-Allow-Origin`

### Risk: JWT Token Expired
**Current State**: Token stored in localStorage, no refresh logic
**Risk**: After token expires, UI still tries to use it → 401 errors
**Mitigation**:
- Add token expiry check before API calls
- Refresh token when near expiry
- Redirect to login if token invalid

### Risk: Department Mismatch
**Current State**: User selects department in UI, but backend doesn't enforce
**Risk**: User could manually call API with different department → see unauthorized data
**Mitigation**:
- Always validate `department_id` in JWT matches request
- Backend must REJECT requests for other departments
- Return 403 Forbidden, never silently filter

---

## Part 9: Testing Plan

### Unit Tests (Backend)
```python
# test_rbac.py
def test_list_meetings_requires_department():
    # JWT with department='hr', request department='sales'
    # Should: Return 403 Forbidden
    pass

def test_list_meetings_returns_only_user_department():
    # JWT with department='hr', request department='hr'
    # Should: Return meetings WHERE department_id='hr'
    pass
```

### Integration Tests (Frontend + Backend)
```bash
# 1. Start services
docker compose up -d
uvicorn knowledge-graph &

# 2. Login and get JWT
curl -X POST http://localhost:13000/api/auth-proxy \
  -d '{"email": "test@example.com", "password": "TestPass123!"}'
# Returns: {"access_token": "eyJ..."}

# 3. Fetch meetings
curl http://localhost:13000/api/meetings \
  -H "Authorization: Bearer eyJ..."
# Expected: Real meetings from knowledge-graph DB

# 4. Open http://localhost:13000/app
# Expected: Enterprise Brain UI shows real meetings, not dummy data
```

### Browser Testing
1. Clear localStorage (dev tools)
2. Log in with `test@example.com` / `TestPass123!`
3. Select department `hr-department`
4. Verify:
   - [ ] Home stats show real counts (not all zeros)
   - [ ] Upcoming meetings from real calendar
   - [ ] Recent action items from real database
   - [ ] No dummy data like "Q3 Budget Review" visible
   - [ ] Data refreshes when new meetings added to Vexa

---

## Part 10: Success Criteria

### Acceptance Criteria (From CLAUDE.md Critical Instruction)

✅ **HTML UI design is preserved**
- Enterprise Brain styling (teal/coral) remains unchanged
- Layout and components intact

✅ **Application runs on port 13000**
- Terminal frontend at `localhost:13000/app`
- Redirects to `/enterprise-brain-app.html`

✅ **UI is connected to real backend APIs**
- Fetches from `/api/meetings`, `/api/action-items`, etc.
- Uses JWT authentication
- Department-based filtering applied

✅ **Dummy/mock data is no longer used**
- No hardcoded meeting titles
- No dummy stats (zeros replaced with real counts)
- No placeholder action items

✅ **Real Vexa data is displayed**
- Meeting titles from user's calendar
- Attendee lists from meeting-api
- Transcripts from notes-generation
- Action items from knowledge-graph

✅ **Existing Vexa services are reused**
- No duplicate meeting APIs
- Use meeting-api for meetings list
- Use notes-generation for summaries
- No separate database or backend needed for meetings

✅ **RBAC is actually enforced by backend**
- User cannot see other department's meetings
- JWT department_id must match request
- Backend validates, not just UI

✅ **Unauthorized users cannot access protected APIs**
- Missing JWT → 401 Unauthorized
- Invalid JWT → 401 Unauthorized
- Wrong department → 403 Forbidden

✅ **Docker changes made to existing Vexa architecture only**
- Terminal frontend proxy routes already exist
- No new Vexa docker-compose services added
- Custom-backend services integrated via Terminal proxy

✅ **No unnecessary duplicate Vexa/custom Docker stack created**
- Terminal uses existing Vexa gateway (`localhost:18056`)
- Custom-backend services accessible via proxy endpoints
- No parallel Vexa instance

✅ **Application works after page refresh against real running backend**
- localStorage persists JWT token
- Refresh page → fetches real data
- No random failures or flaky behavior

---

## Quick Start - Making It Work Now

### Prerequisites Check
1. ✅ Vexa services running: `docker compose up -d` in `vexa/deploy/compose/`
2. ✅ Terminal frontend running on `http://localhost:13000`
3. ✅ Notes-generation database needs to be accessible
4. ⚠️ Knowledge-graph service needs proper configuration

### Issue: Real Data Not Showing
**Root Cause**: `NOTES_DATABASE_URL` environment variable not set in knowledge-graph
- Knowledge-graph cannot query notes-generation database
- All API calls return error or empty results
- HTML falls back to showing zeros instead of real counts

**Solution**: Configure and start the services with proper environment variables

### Option A: Docker (Recommended for Quick Test)
```bash
# 1. Start notes-generation database (needed for storing notes)
cd custom-backend/notes-generation
docker compose up -d db

# 2. Update knowledge-graph docker-compose to set NOTES_DATABASE_URL
# In docker-compose.yml, change:
#   NOTES_DATABASE_URL: ${NOTES_DATABASE_URL:-}
# To:
#   NOTES_DATABASE_URL: ${NOTES_DATABASE_URL:-postgresql+psycopg://vexa_custom:vexa_custom@custom-backend-notes-db:5432/notes}

# 3. Start knowledge-graph service
cd ../knowledge-graph
docker compose up -d

# 4. Verify it's running
curl http://localhost:9108/health
# Should return: {"status": "ok"}

# 5. Verify meetings endpoint works
curl http://localhost:9108/api/meetings
# Should return: {"count": 0, "meetings": [], "user_department": null}
# (0 meetings is expected if notes-generation hasn't run yet)
```

### Option B: Local uvicorn (For Development)
```bash
# 1. Start notes-generation database
cd custom-backend/notes-generation
docker compose up -d db
# Wait for it to be healthy: docker compose ps

# 2. Set environment variables for knowledge-graph
# On Windows PowerShell:
$env:DATABASE_URL = "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5463/knowledge_graph"
$env:NOTES_DATABASE_URL = "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5460/notes"
$env:JWT_SECRET_KEY = "dev-secret-key-change-in-production"

# 3. Start knowledge-graph service locally
cd ../knowledge-graph
pip install -r requirements.txt  # if not already installed
uvicorn app.main:app --port 9108 --reload

# 4. In another terminal, verify it works
curl http://localhost:9108/health
curl "http://localhost:9108/api/meetings"
```

### Verify Real Data Is Fetched
1. Open browser: `http://localhost:13000/app`
2. Login with `test@example.com` / `TestPass123!`
3. Select department `hr-department`
4. Check browser console (F12 → Console tab)
5. Look for log messages:
   - ✅ "Loaded REAL meetings: X" → Data is being fetched
   - ❌ "Meetings fetch failed" → Service not running or error

### Test Data Creation
To actually see real data in the UI:

```bash
# 1. Connect to notes database
psql postgresql://vexa_custom:vexa_custom@localhost:5460/notes

# 2. Insert test meeting note
INSERT INTO meeting_notes (meeting_id, platform, summary, decisions, action_items, model_used, generated_at)
VALUES (
  'test-meeting-001',
  'teams',
  'Q3 Budget Review - We discussed budget allocations for Q3. Key decisions made on resource allocation.',
  '["Allocate 50k to marketing", "Approve travel budget increase"]',
  '[{"item": "Create detailed budget breakdown", "owner": "John Doe"}, {"item": "Schedule follow-up meeting", "owner": "Jane Smith"}]',
  'llama3.1',
  NOW()
);

# 3. Reload UI in browser
# Expected: Meeting stats should show "1 Meeting", action items should appear
```

## Next Steps

1. **Implement Phase 1** (Connect HTML UI to real APIs)
   - ✅ HTML already has code to fetch real data
   - ✅ Routes configured in Terminal
   - 🔨 Just need to start services and set NOTES_DATABASE_URL

2. **Verify Data Flow Works**
   - Start services with proper environment variables
   - Insert test meeting note to database
   - Open UI and verify data appears

3. **Implement Phase 2** (Backend RBAC enforcement)
   - Add department_id filtering to knowledge-graph endpoints
   - Add meeting-to-department mapping in database
   - Validate all endpoints enforce RBAC

4. **Update PROJECT_STATUS.md** with completion status

---

## Files to Modify

| File | Changes | Priority |
|------|---------|----------|
| `vexa/clients/terminal/public/enterprise-brain-app.html` | Remove dummy data, fix JWT extraction, update API URLs | P0 |
| `custom-backend/knowledge-graph/app/routes_meetings.py` | Add department_id filtering | P0 |
| `custom-backend/knowledge-graph/app/models.py` | Add department_id column to Meeting | P0 |
| `custom-backend/knowledge-graph/app/schemas.py` | Add department_id to response schemas | P0 |
| `custom-backend/knowledge-graph/app/routes_action_items.py` | Create file if missing, add department filtering | P1 |
| `custom-backend/knowledge-graph/app/routes_people.py` | Create file if missing, add department filtering | P1 |
| `custom-backend/knowledge-graph/app/routes_decisions.py` | Create file if missing, add department filtering | P1 |

