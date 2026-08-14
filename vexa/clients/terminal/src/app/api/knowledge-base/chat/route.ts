/** POST /api/knowledge-base/chat — proxies to the custom-backend `knowledge-base` service's
 *  POST /chat (KNOWLEDGE_BASE_SERVICE_URL, default http://127.0.0.1:9107). Body:
 *  {question, meeting_ids?, document_ids?, candidate_meeting_ids?, candidate_document_ids?,
 *  disambiguation_text?} — forwarded to the service AS-IS (see app/schemas.py ChatIn there for
 *  the authoritative shape); this route only validates `question` and never reconstructs a
 *  narrower body, so new fields the service adds don't silently get dropped here again (#kb-4:
 *  an earlier version of this route hardcoded `{question, document_id}`, which meant the whole
 *  disambiguation protocol never reached the backend even though both ends "worked" in
 *  isolation). The service itself detects a document-generation intent in `question` and
 *  returns `generated_document` inline when it fires — this route is a plain passthrough, no
 *  branching here.
 *
 *  `x-user-id` carries the VALIDATED server-side identity (never a client-supplied value, P20)
 *  through to knowledge-base, which trusts it directly (same same-host pattern meeting-api
 *  already uses for notes-generation, etc.) — knowledge-base has no identity system of its own
 *  and ties chat history rows to whatever id it's given, so every call must send one or history
 *  silently collapses into one shared "anonymous" bucket across every user.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function POST(request: Request) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const body = await request.json().catch(() => null);
  if (!body || typeof body.question !== "string" || !body.question.trim()) {
    return NextResponse.json({ error: "'question' is required" }, { status: 400, headers: NO_STORE });
  }

  try {
    const r = await fetch(`${kbBase()}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-user-id": String(me.userId) },
      body: JSON.stringify(body),
      // Chat can trigger a full document draft (higher top_k + a longer Ollama generation) — give
      // it real headroom rather than the plain-answer path's shorter budget.
      signal: AbortSignal.timeout(180000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
