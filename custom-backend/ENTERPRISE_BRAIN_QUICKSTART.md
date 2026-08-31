# Enterprise Brain - Quick Start Guide

**Goal**: Get the Enterprise Brain UI displaying real data from your Vexa meetings and notes.

**Current Status**:
- ✅ Vexa services (meeting-api, gateway) available
- ✅ Terminal frontend at localhost:13000
- ✅ Enterprise Brain HTML UI created at `/enterprise-brain-app.html`
- ✅ Backend integration code written
- ⚠️ Services not yet connected to each other
- ⚠️ No real data flowing through UI

---

## Quick Start (5 minutes)

### Prerequisites
- Docker Desktop running
- PowerShell (Windows)
- Git Bash or equivalent terminal

### Step 1: Start Services

**On Windows PowerShell** (run as administrator if needed):
```powershell
cd C:\Users\Harshada.Pohane\custom-backend
.\START_SERVICES.ps1
```

This script will:
1. Start notes-generation database (PostgreSQL at port 5460)
2. Configure knowledge-graph with proper database connection
3. Start knowledge-graph service (Python/FastAPI at port 9108)
4. Insert test meeting data
5. Verify all services are running

### Step 2: Access the Application
1. Open browser: `http://localhost:13000/app`
2. Login with: `test@example.com` / `TestPass123!`
3. Select department: `hr-department`
4. **Expected**: Real meeting data appears with test meeting "Q3 Budget Review"

### Step 3: Verify in Browser Console
Press `F12` to open Developer Tools → Console tab.

**Expected output** (success):
```
🔄 Fetching REAL data from your application...
✅ Loaded REAL meetings: 1
✅ Loaded entities: 0
✅ Real data merged into UI
   Meetings: 1
   Action Items: 3
   Decisions: 3
```

**If you see errors**:
- "Meetings fetch failed" → Knowledge-graph service not running, check `docker compose ps`
- "Could not decode token" → Check that authToken is in localStorage
- "Graph fetch failed" → The graph endpoint is optional, this is OK

---

## Detailed Setup (If Quick Start Doesn't Work)

### Verify Vexa Services Are Running
```bash
cd C:\Users\Harshada.Pohane\vexa\deploy\compose

# Start Vexa if not running
docker compose up -d

# Verify services
docker compose ps
```

Expected running services:
- `gateway` - port 18056
- `meeting-api` - port 18080
- `admin-api` - port 18057
- `postgres` - port 5458 (Vexa database)
- `redis` - port 6379
- `minio` - port 9000

### Start Custom-Backend Services (Manual Steps)

#### Option A: Docker (Recommended)
```bash
# 1. Start notes database
cd C:\Users\Harshada.Pohane\custom-backend\notes-generation
docker compose up -d db

# Wait for it to be healthy
docker compose ps db  # Should show "healthy"

# 2. Start knowledge-graph
cd ..\knowledge-graph
docker compose up -d

# Wait for it to be healthy
docker compose ps knowledge-graph  # Should show "healthy"

# 3. Verify it's working
curl http://localhost:9108/health
# Should return: {"status": "ok"}
```

#### Option B: Local Python (For Development)
```bash
# 1. Start notes database (still need Docker for this)
cd C:\Users\Harshada.Pohane\custom-backend\notes-generation
docker compose up -d db
Start-Sleep 10

# 2. Set environment variables (PowerShell)
$env:DATABASE_URL = "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5463/knowledge_graph"
$env:NOTES_DATABASE_URL = "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5460/notes"
$env:JWT_SECRET_KEY = "dev-secret-key-change-in-production"

# 3. Install dependencies (first time only)
cd ..\knowledge-graph
pip install -r requirements.txt

# 4. Run knowledge-graph locally
uvicorn app.main:app --port 9108 --reload
```

### Insert Test Data

Option 1: Using SQL directly
```bash
# Connect to notes database
docker exec -it custom-backend-notes-db psql -U vexa_custom -d notes

# Then paste this SQL:
INSERT INTO meeting_notes (meeting_id, platform, summary, decisions, action_items, model_used, generated_at)
VALUES (
  'test-meeting-001',
  'teams',
  'Q3 Budget Review - We discussed Q3 budget allocations and resource planning. The team approved budget increases for marketing and travel.',
  '[
    "Allocate 50k to marketing",
    "Approve travel budget increase",
    "Finalize hiring plan"
  ]'::json,
  '[
    {"item": "Create detailed budget breakdown", "owner": "John Doe"},
    {"item": "Schedule follow-up meeting", "owner": "Jane Smith"},
    {"item": "Review hiring proposals", "owner": "Robert Williams"}
  ]'::json,
  'llama3.1',
  NOW()
);
```

Option 2: Create SQL file and run it
```bash
# Create a file: C:\temp\test-data.sql
# Content: (the INSERT statement above)

# Run it
docker exec custom-backend-notes-db psql -U vexa_custom -d notes -f /dev/stdin < C:\temp\test-data.sql
```

### Verify Services Are Connected

```bash
# 1. Check knowledge-graph can connect to notes database
curl http://localhost:9108/api/meetings

# Expected response:
# {"count": 1, "meetings": [...], "user_department": null}

# 2. Check Terminal proxy can reach knowledge-graph
curl http://localhost:13000/api/knowledge-graph/meetings

# Expected: Same as above (if auth not required)
```

---

## Troubleshooting

### Issue: "Meetings fetch failed" in Browser Console

**Cause**: Knowledge-graph service not running or not accessible

**Fix**:
```bash
# Check if service is running
docker ps | grep knowledge-graph

# If not running:
cd custom-backend/knowledge-graph
docker compose up -d

# Check logs
docker compose logs knowledge-graph

# Look for "INFO:     Uvicorn running on..."
```

### Issue: "Could not decode token"

**Cause**: authToken not in localStorage or malformed

**Fix**:
1. Open DevTools (F12)
2. Go to Application → Local Storage → localhost:13000
3. Check if `authToken` key exists
4. Try logging out and back in
5. Check that login was successful (should see "Bearer token" message)

### Issue: HTTP 401 / 403 Errors

**Cause**: Token expired or department mismatch

**Fix**:
1. Clear localStorage: `localStorage.clear()` in console
2. Refresh page: `F5`
3. Log in again
4. Verify `selectedDepartment` is set to `hr-department`

### Issue: Database Connection Error

**Cause**: PostgreSQL not running or wrong credentials

**Fix**:
```bash
# Check if databases are running
docker ps | grep -i postgres

# Check database health
docker compose -f notes-generation/docker-compose.yml ps db
docker compose -f knowledge-graph/docker-compose.yml ps db

# Verify credentials (should be vexa_custom/vexa_custom)
docker compose logs notes-generation | grep -i password
```

### Issue: CORS Errors in Browser Console

**Cause**: Cross-origin request to knowledge-graph failed

**Fix**:
1. Verify knowledge-graph has CORS enabled
   - Check `app/main.py` for `CORSMiddleware`
2. Use Terminal proxy instead of direct calls
   - Direct call: `http://localhost:9108/meetings` ❌
   - Via proxy: `/api/knowledge-graph/meetings` ✅

---

## Architecture Diagram

```
User Browser (http://localhost:13000)
    ↓
Terminal Frontend (Next.js on port 13000)
    ├→ /login → Auth Service (port 9101)
    │           Returns JWT token with department_id
    │
    ├→ /department-select → Fetch departments from `/api/knowledge-graph/departments`
    │                       User selects department
    │
    └→ /app → Redirects to `/enterprise-brain-app.html`
              ↓
              HTML/React UI
              ├→ Reads JWT + department from localStorage
              ├→ Fetches `/api/knowledge-graph/meetings?department_id=hr-department`
              │  ↓
              │  Terminal Proxy (`/api/[...path]`)
              │  ↓
              │  Knowledge-Graph Service (http://localhost:9108)
              │  ├→ Connects to notes-generation database (localhost:5460)
              │  └→ Returns real meeting data with summaries, decisions, action items
              │
              └→ Renders real data in UI dashboard
```

---

## Data Flow

### Meeting Data Path
1. **Vexa Meeting API** captures meetings
2. **Notes-Generation Service** generates summaries via webhook
3. **Notes stored in database** (localhost:5460 in Docker)
4. **Knowledge-Graph queries notes DB** when UI requests `/api/meetings`
5. **Terminal proxy forwards request** to knowledge-graph
6. **HTML UI receives data** and renders it

### Action Items Data Path
1. **Notes contain action items** as JSON array
2. **Knowledge-Graph extracts them** from notes via routes_meetings.py
3. **UI displays action items** with owner and due date
4. **Users can filter/sort** by assignee or status

---

## Next Steps After Getting Real Data Working

1. **Create more test data** for different meetings/departments
2. **Test RBAC**: Verify users can only see their department's data
3. **Add real data**: Connect actual Vexa meetings (from Graph API or bot transcripts)
4. **Implement missing features**:
   - Status tracking for action items
   - Due date management
   - Assignment of action items
   - Meeting recordings and transcripts
5. **Deploy**: Move from localhost to production environment

---

## File Locations

| Component | Location | Port |
|-----------|----------|------|
| Vexa Services | `vexa/deploy/compose/` | 18056-18100 |
| Terminal Frontend | `vexa/clients/terminal/` | 13000 |
| Enterprise Brain UI | `vexa/clients/terminal/public/enterprise-brain-app.html` | 13000 |
| Knowledge-Graph Service | `custom-backend/knowledge-graph/` | 9108 |
| Notes Database | `custom-backend/notes-generation/docker-compose.yml` | 5460 |
| Knowledge-Graph Database | `custom-backend/knowledge-graph/docker-compose.yml` | 5463 |

---

## Support

If real data still doesn't appear:
1. Check browser console for errors (F12)
2. Check service logs: `docker compose logs knowledge-graph`
3. Check database has data: `docker exec custom-backend-notes-db psql -U vexa_custom -d notes -c "SELECT COUNT(*) FROM meeting_notes;"`
4. Verify services are healthy: `docker compose ps`

---

## Key Configuration Files Modified

- ✅ `custom-backend/knowledge-graph/docker-compose.yml` - Added NOTES_DATABASE_URL
- ✅ `custom-backend/knowledge-graph/app/routes_meetings.py` - Fetches from notes database
- ✅ `vexa/clients/terminal/public/enterprise-brain-app.html` - Fetches real data
- ✅ `vexa/clients/terminal/src/app/api/knowledge-graph/meetings/route.ts` - Terminal proxy route

