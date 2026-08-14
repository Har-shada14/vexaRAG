# api/notes (generated meeting notes — read-only)

Server-side proxy to the custom-backend `notes-generation` service's `GET /notes/{meetingId}`.
Read-only: generation itself happens automatically off Vexa's `meeting.completed` webhook (see
`custom-backend/notes-generation/README.md`), not through this route. `currentUser.ts` mirrors
`api/consent/currentUser.ts` — identity resolved from the validated `vexa-token` auth cookie.
See `[meetingId]/README.md` for the route itself.
