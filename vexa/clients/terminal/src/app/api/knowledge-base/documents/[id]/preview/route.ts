/** GET /api/knowledge-base/documents/{id}/preview — proxies to the custom-backend `knowledge-base`
 *  service's GET /documents/{id}/preview, streaming back a browser-renderable rendering of a
 *  Source: the raw file (PDF/TXT — browsers render these natively) or, for DOCX, mammoth-converted
 *  HTML — always with an inline Content-Disposition (passed through as-is from the backend,
 *  which sets it deliberately), never a download prompt. Opened via a plain
 *  `<a target="_blank">` in documents.tsx's DocumentRow — a genuine new BROWSER tab, not an
 *  in-app viewer (an earlier <iframe>-based in-app tab was removed per correction). Retires the
 *  old .../file route (attachment-disposition download) — nothing else in this app used it.
 */
import { NextResponse } from "next/server";
import { currentUser } from "../../../currentUser";

export const dynamic = "force-dynamic";

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function GET(_request: Request, ctx: { params: Promise<{ id: string }> }) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status });

  const { id } = await ctx.params;
  try {
    const r = await fetch(`${kbBase()}/documents/${encodeURIComponent(id)}/preview`, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (!r.ok) {
      const detail = await r.text().catch(() => "");
      return NextResponse.json({ error: `preview not available (${r.status})`, detail: detail.slice(0, 200) }, { status: r.status });
    }
    const headers = new Headers();
    const contentType = r.headers.get("content-type");
    const contentDisposition = r.headers.get("content-disposition");
    if (contentType) headers.set("Content-Type", contentType);
    if (contentDisposition) headers.set("Content-Disposition", contentDisposition);
    return new NextResponse(r.body, { status: 200, headers });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502 });
  }
}
