/** POST /api/knowledge-graph/graph/facts/{factId}/resolve — proxies to the custom-backend
 *  `knowledge-graph` service's POST /graph/facts/{id}/resolve. Body: {confirm: boolean}.
 *  Confirmed -> state="linked" (keeps the guessed match); rejected -> state="unlinked" (clears
 *  it). The review queue's confirm/reject buttons call this directly.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../../../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kgBase(): string {
  return (process.env.KNOWLEDGE_GRAPH_SERVICE_URL || "http://127.0.0.1:9108").replace(/\/+$/, "");
}

export async function POST(request: Request, { params }: { params: Promise<{ factId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { factId } = await params;
  const body = (await request.json().catch(() => null)) as { confirm?: boolean } | null;
  if (typeof body?.confirm !== "boolean") {
    return NextResponse.json({ error: "'confirm' must be a boolean" }, { status: 400, headers: NO_STORE });
  }

  try {
    const r = await fetch(`${kgBase()}/graph/facts/${encodeURIComponent(factId)}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: body.confirm }),
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-graph service timed out" : "Knowledge-graph service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
