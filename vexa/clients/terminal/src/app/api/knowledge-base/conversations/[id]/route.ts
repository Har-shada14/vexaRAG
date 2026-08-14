/** GET/DELETE /api/knowledge-base/conversations/{id} — proxies to the custom-backend
 *  `knowledge-base` service's GET/DELETE /chat/conversations/{id}, owner-scoped via `x-user-id`
 *  (the VALIDATED server-side identity, never a client-supplied value, P20). The service itself
 *  404s an id that doesn't belong to the caller — same as a truly-missing one, never revealing
 *  that a different user's conversation exists.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function GET(_request: Request, ctx: { params: Promise<{ id: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { id } = await ctx.params;
  try {
    const r = await fetch(`${kbBase()}/chat/conversations/${encodeURIComponent(id)}`, {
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

export async function DELETE(_request: Request, ctx: { params: Promise<{ id: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { id } = await ctx.params;
  try {
    const r = await fetch(`${kbBase()}/chat/conversations/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: { "x-user-id": String(me.userId) },
      signal: AbortSignal.timeout(10000),
    });
    // A bare 204 has no body — translate to a small JSON success body, matching every other
    // mutating route in this app, since getJson() always calls .json() on the response.
    if (r.status === 204) return NextResponse.json({ success: true }, { status: 200, headers: NO_STORE });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
