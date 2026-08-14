# teams-chat-connector

Pulls Microsoft Teams chat/channel messages via the Graph API
(`/chats/{id}/messages`, `/teams/{id}/channels/{id}/messages`), so a chat thread —
not a meeting — can feed Minutes-of-Meeting / action-item generation.

**Why this exists as a separate service**: confirmed by codebase search that Vexa
has no such feature. Its only "Teams chat" code (`teams-capture` module) reads the
in-meeting chat panel via DOM observation while a bot is already inside a live
call — it cannot reach a standalone chat thread, and does not use the Graph API at
all.

## Status — STUBBED, blocked on external setup

`GET /health` works and reports `"stubbed": true`. **No Graph calls can be made
yet** — this requires an Azure AD app registration first:

1. Register an app in Azure AD (Entra ID).
2. Grant `Chat.Read` and/or `ChannelMessage.Read.All` (application or delegated,
   depending on whether this polls on a schedule or acts as the signed-in user).
3. Get admin consent for the tenant.
4. Note the tenant id, client id, and client secret/certificate — these become this
   service's config once un-stubbed.

Do not build the actual Graph calls until that registration exists — there is
nothing to test against without it.

## Run

```bash
cd custom-backend/teams-chat-connector
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9106
```

## Next (after Azure AD registration lands)

1. MSAL client-credentials (or delegated) auth against Graph.
2. `GET /chats/{chat_id}/messages` polling or a Graph **subscription** (webhook) for
   near-real-time delivery — subscription is preferable but needs a public HTTPS
   callback URL, so polling may be the pragmatic first cut.
3. Feed pulled messages into `notes-generation` the same way a meeting transcript
   does.
