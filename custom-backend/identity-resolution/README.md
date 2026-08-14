# identity-resolution

Resolves a name mentioned in a question or transcript ("what did Nisha say about
the audit?") to a canonical `person_id`, and disambiguates when a project has more
than one person with that name (or a nickname/short form).

## Status

Scaffold only. `GET /health` works. No routes, no DB, no matching logic yet.

## Run

```bash
cd custom-backend/identity-resolution
pip install -r requirements.txt
uvicorn app.main:app --reload --port 9103
```

## Next (build one at a time)

1. Person + alias model, scoped to a project (calls `projects` to check scope).
2. `POST /resolve` — given free text + a project id, return either a single
   `person_id` or a disambiguation list (`[{person_id, name, distinguishing_context}]`).
3. A feedback endpoint so a manual disambiguation choice gets remembered next time.
