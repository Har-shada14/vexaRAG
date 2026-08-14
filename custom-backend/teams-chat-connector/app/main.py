"""teams-chat-connector — pulls Microsoft Teams chat/channel messages via the
Microsoft Graph API, independent of any live meeting.

STUBBED: blocked until an Azure AD app registration (with Chat.Read /
ChannelMessage.Read.All permissions, admin-consented) is available. See README.md.

Built as a separate service because this does not exist in Vexa at all — confirmed
by codebase search: Vexa's only "Teams chat" code reads the in-meeting chat PANEL
via DOM scraping while a bot is already in a live call; there is no Graph API
integration anywhere for standalone channel/chat ingestion.

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and
of every other custom-backend service — no shared imports, no shared process.
"""
from fastapi import FastAPI

app = FastAPI(title="teams-chat-connector")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "teams-chat-connector", "stubbed": True}
