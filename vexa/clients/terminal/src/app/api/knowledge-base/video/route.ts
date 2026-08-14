/** POST /api/knowledge-base/video — proxies to the custom-backend `knowledge-base` service's
 *  POST /video (KNOWLEDGE_BASE_SERVICE_URL, default http://127.0.0.1:9107). Forwards a multipart
 *  upload as-is (the incoming FormData's boundary/body pass straight through — no re-encoding)
 *  and returns the created `documents` row with status "processing" — same shape as
 *  ../audio/route.ts's own POST, just a different backend route (video gets its audio track
 *  extracted then transcribed, not parsed or transcribed directly). Listing stays on the
 *  existing GET /api/knowledge-base/documents — video rows are just more rows in that same
 *  list, no separate video-listing route needed (COR-21).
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

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return NextResponse.json({ error: "Expected multipart/form-data with a 'file' field" }, { status: 400, headers: NO_STORE });
  }

  try {
    const r = await fetch(`${kbBase()}/video`, {
      method: "POST",
      body: form,
      // Just covers the upload+enqueue — audio extraction + transcription run in the background,
      // same as audio's own transcription step already does (see ../audio/route.ts's comment).
      signal: AbortSignal.timeout(60000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status, headers: NO_STORE });
  } catch (err) {
    const timeout = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json({ error: timeout ? "Knowledge-base service timed out" : "Knowledge-base service unreachable" }, { status: 502, headers: NO_STORE });
  }
}
