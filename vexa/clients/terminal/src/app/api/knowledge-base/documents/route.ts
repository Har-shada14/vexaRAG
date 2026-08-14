/** GET/POST /api/knowledge-base/documents — proxies to the custom-backend `knowledge-base`
 *  service's GET/POST /documents (KNOWLEDGE_BASE_SERVICE_URL, default http://127.0.0.1:9107).
 *  GET lists uploaded documents with status (processing/ready/failed); POST forwards a
 *  multipart upload as-is (the incoming FormData's boundary/body pass straight through — no
 *  re-encoding) and returns the created row with status "processing".
 */
import { NextResponse } from "next/server";
import { currentUser } from "../currentUser";

export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store, no-cache, must-revalidate" } as const;

function kbBase(): string {
  return (process.env.KNOWLEDGE_BASE_SERVICE_URL || "http://127.0.0.1:9107").replace(/\/+$/, "");
}

export async function GET() {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  try {
    const r = await fetch(`${kbBase()}/documents`, { cache: "no-store", signal: AbortSignal.timeout(10000) });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}

export async function POST(request: Request) {
  const me = await currentUser();
  if (!me.ok) return NextResponse.json({ error: me.error }, { status: me.status, headers: NO_STORE });

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return NextResponse.json({ error: "Expected multipart/form-data with a 'file' field" }, { status: 400, headers: NO_STORE });
  }

  try {
    const r = await fetch(`${kbBase()}/documents`, {
      method: "POST",
      body: form,
      signal: AbortSignal.timeout(60000), // parsing large PDFs/embedding calls happen in the background; this just covers the upload+enqueue
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
