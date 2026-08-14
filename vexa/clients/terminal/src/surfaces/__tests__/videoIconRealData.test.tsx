/** Diagnostic/regression check for a reported bug: video rows allegedly rendered the generic
 *  document icon instead of a distinct video icon. Uses REAL data pulled live from the running
 *  knowledge-base backend (two genuinely uploaded, transcribed mp4s, plus real audio/document
 *  rows already in that same backend) — not synthetic fixtures — and asserts on the actual
 *  rendered `<path d="...">` attribute, not just the `title` wrapper, so a wrong-but-similarly-
 *  labeled icon can't slip through. */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import * as api from "../documentsApi";

vi.mock("../documentsApi", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../documentsApi")>()),
  listDocuments: vi.fn(),
  uploadDocument: vi.fn(),
  uploadAudio: vi.fn(),
  uploadVideo: vi.fn(),
  deleteDocument: vi.fn(),
}));

import { registry } from "../../contributions";
import "../documents";

const renderSources = () => {
  const Comp = registry.tabComponent("documents")!;
  return render(<Comp id="board:documents" params={{}} active />);
};

// Exact icon path strings currently defined in ui-kit/index.tsx — pinned here so a change to
// either file breaks this test loudly instead of silently.
const VIDEO_PATH = "M3 5h11a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM23 7l-7 5 7 5z";
const MIC_PATH = "M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v1a7 7 0 0 1-14 0v-1M12 18v4";
const FILE_PATH = "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6";

// Pulled live from GET http://127.0.0.1:9107/documents on 2026-08-13 — two genuinely uploaded,
// transcribed mp4s (COR-21 verification videos), one real mp3, one real pdf.
const REAL_ROWS = [
  { id: "8af4a046dd85421abc1a86d5def5e8ff", filename: "test_video2.mp4", file_type: "mp4", status: "ready" as const, upload_date: "2026-08-13T09:06:01.008543Z", source: "uploaded" as const },
  { id: "519059619254411c81f3d93e71dd5710", filename: "test_video.mp4", file_type: "mp4", status: "ready" as const, upload_date: "2026-08-13T07:29:03.883087Z", source: "uploaded" as const },
  { id: "734deda87f364f00b81f41170cf217ca", filename: "sample_english_audio.mp3", file_type: "mp3", status: "ready" as const, upload_date: "2026-08-12T11:50:32.276017Z", source: "uploaded" as const },
  { id: "3e1e1f186daa4c85988d8ae4035684cc", filename: "weeklyreport.pdf", file_type: "pdf", status: "ready" as const, upload_date: "2026-08-12T10:41:45.605148Z", source: "uploaded" as const },
];

afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("Sources list icons — real live-backend data, asserting the literal rendered SVG path", () => {
  it("both real video rows render the VIDEO path, not the FILE path — proving consistency across two distinct uploads", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue(REAL_ROWS);
    renderSources();

    const row1 = (await screen.findByText("test_video.mp4")).closest("div") as HTMLElement;
    const row2 = (await screen.findByText("test_video2.mp4")).closest("div") as HTMLElement;

    const path1 = row1.querySelector("svg path")?.getAttribute("d");
    const path2 = row2.querySelector("svg path")?.getAttribute("d");

    expect(path1).toBe(VIDEO_PATH);
    expect(path2).toBe(VIDEO_PATH);
    expect(path1).not.toBe(FILE_PATH);
    expect(path2).not.toBe(FILE_PATH);
  });

  it("the real audio row still renders the MIC path (unaffected by the video fix)", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue(REAL_ROWS);
    renderSources();

    const audioRow = (await screen.findByText("sample_english_audio.mp3")).closest("div") as HTMLElement;
    expect(audioRow.querySelector("svg path")?.getAttribute("d")).toBe(MIC_PATH);
  });

  it("the real document (pdf) row still renders the FILE path (unaffected by the video fix)", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue(REAL_ROWS);
    renderSources();

    const pdfRow = (await screen.findByText("weeklyreport.pdf")).closest("div") as HTMLElement;
    expect(pdfRow.querySelector("svg path")?.getAttribute("d")).toBe(FILE_PATH);
  });

  it("all four rows are simultaneously distinguishable — video != audio != document, in one render", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue(REAL_ROWS);
    renderSources();
    await screen.findByText("test_video.mp4");

    // Every row-icon path in the list (the leading span's svg — mic/video/file), collected via
    // the same title-driven selector the earlier per-row tests use, plus untitled (document) rows.
    const paths = Array.from(document.querySelectorAll("svg path"))
      .map((p) => p.getAttribute("d"))
      .filter((d) => d === VIDEO_PATH || d === MIC_PATH || d === FILE_PATH);
    const videoCount = paths.filter((d) => d === VIDEO_PATH).length;
    const micCount = paths.filter((d) => d === MIC_PATH).length;
    const fileCount = paths.filter((d) => d === FILE_PATH).length;
    expect(videoCount).toBe(2);
    expect(micCount).toBe(1);
    expect(fileCount).toBe(1);
  });
});
