"""Consent service - minimal FastAPI app for meeting gate and UI consent chip.

Endpoints:
1. GET /consent/{native_meeting_id}/gate - meeting-api bot spawn gate
   Returns 200 to ALLOW, 403 to DENY

2. GET /consent/{meeting_id} - terminal UI consent status
   Returns status: 'needed', 'granted', or 'denied'

3. POST /consent/{meeting_id} - terminal UI consent decision
   Receives decision: 'allow' or 'deny'
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="Consent Service")

# In-memory store for consent decisions: {meeting_id: "granted" | "denied"}
consent_decisions = {}


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/consent/{native_meeting_id}/gate")
async def consent_gate(native_meeting_id: str):
    """Check consent for a meeting (meeting-api gate).

    Returns 200 to allow the meeting, 403 to deny.
    """
    # ALLOW all meetings by default (return 200)
    return JSONResponse(
        status_code=200,
        content={
            "meeting_id": native_meeting_id,
            "allowed": True,
            "status": "allowed"
        }
    )


@app.get("/consent/{meeting_id}")
async def consent_status(meeting_id: str):
    """Get consent status for a meeting (terminal UI endpoint).

    Called by terminal UI to display consent chip.
    Returns consent status: 'needed', 'granted', or 'denied'.
    """
    status = consent_decisions.get(meeting_id, "needed")
    return JSONResponse(
        status_code=200,
        content={
            "status": status,
            "decided_at": None
        }
    )


@app.post("/consent/{meeting_id}")
async def set_consent(meeting_id: str, request: Request):
    """Set consent decision for a meeting (terminal UI endpoint).

    Receives decision: 'allow' or 'deny' from the terminal UI.
    """
    try:
        body = await request.json()
    except Exception:
        body = {}

    decision = body.get("decision", "allow")
    status = "granted" if decision == "allow" else "denied"

    # Store the decision
    consent_decisions[meeting_id] = status

    return JSONResponse(
        status_code=200,
        content={
            "status": status,
            "decided_at": None
        }
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9102)
