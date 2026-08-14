/** GET /api/knowledge-graph/graph/project/{projectId} — proxies to the custom-backend
 *  `knowledge-graph` service's GET /graph/project/{id}: meetings, decisions, action items, and
 *  state="linked" generic facts pointing at this project.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kgBase(): string {
  return (process.env.KNOWLEDGE_GRAPH_SERVICE_URL || "http://127.0.0.1:9108").replace(/\/+$/, "");
}

export async function GET(_request: Request, { params }: { params: Promise<{ projectId: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  const { projectId } = await params;
  try {
    const r = await fetch(`${kgBase()}/graph/project/${encodeURIComponent(projectId)}`, {
      cache: "no-store", signal: AbortSignal.timeout(10000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-graph service timed out" : "Knowledge-graph service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
