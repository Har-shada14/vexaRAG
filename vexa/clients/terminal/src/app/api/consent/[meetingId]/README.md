# api/consent/[meetingId]

`GET` returns `{ meeting_id, status: "needed"|"granted"|"denied", user_id?, decided_at? }`.
`POST { decision: "allow"|"deny" }` records the decision; `user_id` is resolved server-side
from the logged-in user's session and is never taken from the request body. Both forward to
the `projects` custom-backend service (`PROJECTS_SERVICE_URL`, default `http://127.0.0.1:9102`),
which is where the actual enforcement gate (`GET /consent/{id}/gate`) lives. Unconfigured or
unreachable deployments answer 502/503 with a human-readable error instead of failing silently.
