/** GET /api/knowledge-base/history — proxies to the custom-backend `knowledge-base` service's
 *  GET /chat/history (KNOWLEDGE_BASE_SERVICE_URL, default http://127.0.0.1:9107). Owner-scoped
 *  via `x-user-id` — the VALIDATED server-side identity (never a client-supplied value, P20),
 *  same as api/knowledge-base/chat's own passthrough. Query params (`limit`, `before`) forward
 *  as-is for cursor pagination — see app/main.py's get_chat_history for the authoritative shape.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function GET(request: Request) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const qs = new URL(request.url).searchParams.toString();
  try {
    const r = await fetch(`${kbBase()}/chat/history${qs ? `?${qs}` : ""}`, {
      headers: { "x-user-id": String(me.userId) },
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
