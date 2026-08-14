# api/consent (per-meeting data-processing consent)

Server-side proxy to the custom-backend `projects` service's per-meeting Allow/Deny consent —
the enforcement gate downstream custom-backend services (notes-generation, email-sender, …)
check before acting on a meeting's transcript. `currentUser.ts` mirrors `api/tokens/currentUser.ts`:
identity is resolved from the validated `vexa-token` auth cookie, never from the client (P20).
See `[meetingId]/README.md` for the route itself.
