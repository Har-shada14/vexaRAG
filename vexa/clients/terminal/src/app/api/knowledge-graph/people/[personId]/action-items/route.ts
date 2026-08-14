/** GET /api/knowledge-graph/people/{personId}/action-items — proxies to the custom-backend
 *  `knowledge-graph` service's GET /people/{id}/action-items — "what has this person been
 *  assigned across all meetings," joined with meeting title/date for context.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kgBase(): string {
  return (process.env.KNOWLEDGE_GRAPH_SERVICE_URL || "http://127.0.0.1:9108").replace(/\/+$/, "");
}

export async function GET(_request: Request, { params }: { params: Promise<{ personId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { personId } = await params;
  try {
    const r = await fetch(`${kgBase()}/people/${encodeURIComponent(personId)}/action-items`, {
      cache: "no-store", signal: AbortSignal.timeout(10000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-graph service timed out" : "Knowledge-graph service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
