/** GET /api/knowledge-base/files/{filename} — proxies to the custom-backend `knowledge-base`
 *  service's GET /files/{filename} (KNOWLEDGE_BASE_SERVICE_URL, default
 *  http://127.0.0.1:9107), streaming a generated document back for download. Read-only,
 *  filename-only — the service itself resolves it within its own generated-files directory.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../currentUser";

export const dynamic = "force-dynamic";

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function GET(_request: Request, ctx: { params: Promise<{ filename: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status });

  const { filename } = await ctx.params;
  try {
    const r = await fetch(`${kbBase()}/files/${encodeURIComponent(filename)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (!r.ok) {
      const detail = await r.text().catch(() => "");
      return NextResponse.json({ error: `file not found (${r.status})`, detail: detail.slice(0, 200) }, { status: r.status });
    }
    const headers = new Headers();
    const contentType = r.headers.get("content-type");
    const contentDisposition = r.headers.get("content-disposition");
    if (contentType) headers.set("Content-Type", contentType);
    headers.set("Content-Disposition", contentDisposition || `attachment; filename="${filename}"`);
    return new NextResponse(r.body, { status: 200, headers });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502 });
  }
}
