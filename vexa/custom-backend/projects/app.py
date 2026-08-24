"""Consent service - minimal FastAPI app for meeting gate.

Endpoint: GET /consent/{native_meeting_id}/gate
- Returns 200 to ALLOW a meeting
- Returns 403 to DENY a meeting

This service is called by meeting-api BEFORE spawning a bot.
"""
from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(title="Consent Service")


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/consent/{native_meeting_id}/gate")
async def consent_gate(native_meeting_id: str):
    """Check consent for a meeting.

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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9102)
