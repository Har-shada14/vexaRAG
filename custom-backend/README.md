# custom-backend

The custom product's own backend, built alongside `../vexa/` (a sibling directory —
nothing inside `vexa/` is touched by anything here, aside from the local `.env`
config fixes already applied to get Vexa's stack running for testing).

Vexa's own frontend (`vexa/clients/terminal`) is reused as this product's UI. These
services back the features that don't exist in Vexa at all.

## Architecture decision: separate services, not one shared app

Each subfolder is an **independently runnable FastAPI app** — its own
`requirements.txt`, its own process, its own port — rather than one shared FastAPI
app with separated modules. Reasoning:

- **Dependency isolation.** `knowledge-base` wants `llama-index` + `pgvector`;
  `email-sender` wants `google-api-python-client` + `msal`; `notes-generation` only
  talks to a local Ollama HTTP endpoint. These pull in large, sometimes
  version-picky dependency trees that don't need to sit in the same virtualenv or
  fail the same build if one of them breaks.
- **Independent deploy/scale.** You said it yourself: each needs to be developed,
  tested, and deployed on its own. `teams-chat-connector` is stubbed and blocked on
  an external Azure AD registration — it shouldn't hold up shipping the other six,
  and a shared app would couple their deploys.
- **Consistency with Vexa's own layout.** Vexa's `core/` follows exactly this
  pattern — `core/meetings/services/meeting-api`, `core/agent/services/agent-api`,
  each its own deployable unit with its own `Dockerfile`/`pyproject.toml`. Anyone
  who's worked in `vexa/core/` will recognize this shape immediately in
  `custom-backend/`.

Trade-off, named honestly: this is more processes to run locally during
development (seven `uvicorn` commands instead of one) and, eventually, a compose
file to orchestrate them — deferred until there's real logic worth orchestrating.

## Services and ports

| Service                | Port | Status                                   |
|-------------------------|------|-------------------------------------------|
| `auth`                  | 9101 | register/login/refresh/password-reset built |
| `projects`               | 9102 | scaffold                                   |
| `identity-resolution`    | 9103 | scaffold                                   |
| `notes-generation`       | 9104 | scaffold                                   |
| `email-sender`           | 9105 | scaffold                                   |
| `teams-chat-connector`   | 9106 | scaffold — **stubbed**, blocked on Azure AD app registration |
| `knowledge-base`         | 9107 | scaffold                                   |

Ports are chosen to avoid every port Vexa's own compose stack uses (3000, 5458,
8083, 9000-9001, 13000, 18056-18100).

## Run any one service

```bash
cd custom-backend/<service>
pip install -r requirements.txt
uvicorn app.main:app --reload --port <its port>
# then: curl http://localhost:<port>/health
```

## Status

Folder structure + minimal scaffolds only, per plan. No business logic in any
service yet — each README states what to build next for that service. Nothing here
has a Dockerfile or compose file yet; that comes once there's real behavior to
containerize.
