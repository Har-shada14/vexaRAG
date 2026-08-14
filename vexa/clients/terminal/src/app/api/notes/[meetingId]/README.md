# api/notes/[meetingId]

`GET` forwards to the `notes-generation` custom-backend service (`NOTES_SERVICE_URL`, default
`http://127.0.0.1:9104`) and returns its response verbatim, including a `404` when nothing has
been generated for this meeting yet — the UI (`surfaces/notesView.tsx`) renders that as "not
generated yet", not as an error. Unreachable/timeout → `502` with a human-readable error.
