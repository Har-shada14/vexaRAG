/** DELETE /api/knowledge-base/documents/{id} — proxies to the custom-backend `knowledge-base`
 *  service's DELETE /documents/{id}. Removes the Source both from the list and from retrieval
 *  (its vector-store chunks are deleted too) — for an uploaded file or one saved automatically
 *  from a generated chat document alike, same code path either way. Documents aren't
 *  owner-scoped today (no user_id on the Document model), so unlike history's delete this
 *  doesn't forward x-user-id — only gates on being logged in at all, same as every other
 *  knowledge-base proxy route.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function DELETE(_request: Request, ctx: { params: Promise<{ id: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { id } = await ctx.params;
  try {
    const r = await fetch(`${kbBase()}/documents/${encodeURIComponent(id)}`, {
      method: "DELETE",
      signal: AbortSignal.timeout(15000),
    });
    // A bare 204 has no body — translate to a small JSON success body, matching every other
    // mutating route in this app (e.g. api/knowledge-base/history/[id]'s DELETE), since the
    // shared getJson() client helper always calls .json() on the response.
    if (r.status === 204) return NextResponse.json({ success: true }, { status: 200, headers: NO_STORE });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
