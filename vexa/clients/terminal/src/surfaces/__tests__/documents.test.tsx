/** Drag-and-drop onto the Sources "+ Add Source" area — same accept()/documentsApi.uploadDocument()
 *  path as the click-to-browse "Upload Document" file input, just a second way to hand it a File.
 *  Drives real File objects (correct MIME type + a minimal real signature for each format) through
 *  actual DOM drag events, not a synthetic call into accept() directly. */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
import "../documents"; // registers the "documents" tab kind

const renderSources = () => {
  const Comp = registry.tabComponent("documents")!;
  return render(<Comp id="board:documents" params={{}} active />);
};

// Minimal, real per-format signatures — not just a renamed .txt — so a passing test means the
// drop handler genuinely received a File whose bytes/type match the format it claims to be.
const pdfFile = () => new File(["%PDF-1.4\n%EOF"], "report.pdf", { type: "application/pdf" });
const docxFile = () => new File(["PK\x03\x04docx-zip-stub"], "report.docx", { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
const pptxFile = () => new File(["PK\x03\x04pptx-zip-stub"], "deck.pptx", { type: "application/vnd.openxmlformats-officedocument.presentationml.presentation" });
const xlsxFile = () => new File(["PK\x03\x04xlsx-zip-stub"], "sheet.xlsx", { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
const zipFile = () => new File(["PK\x03\x04unsupported"], "archive.zip", { type: "application/zip" });
const mp3File = () => new File(["ID3"], "recording.mp3", { type: "audio/mpeg" });
const mp4File = () => new File(["\x00\x00\x00\x18ftypmp42"], "clip.mp4", { type: "video/mp4" });

const dropZone = () => screen.getByText(/Add sources here|Drop to upload/).closest("div") as HTMLElement;

const dragEnter = (el: HTMLElement, file?: File) => fireEvent.dragEnter(el, { dataTransfer: { files: file ? [file] : [], dropEffect: "" } });
const dragLeave = (el: HTMLElement) => fireEvent.dragLeave(el, { dataTransfer: { files: [], dropEffect: "" } });
const drop = (el: HTMLElement, file: File) => fireEvent.drop(el, { dataTransfer: { files: [file], dropEffect: "" } });

afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("Sources list — clicking a document opens a genuine new browser tab, never a download or an in-app viewer", () => {
  it.each([
    ["uploaded", "uploaded"],
    ["generated from chat", "generated_chat"],
  ])("a %s document's filename links to /api/knowledge-base/documents/{id}/preview with target=_blank", async (_label, source) => {
    vi.mocked(api.listDocuments).mockResolvedValue([{
      id: "doc-42", filename: "Report.pdf", file_type: "pdf", status: "ready",
      upload_date: "2026-08-12T00:00:00Z", source: source as "uploaded" | "generated_chat",
    }]);
    renderSources();

    const link = await screen.findByText("Report.pdf");
    expect(link.tagName).toBe("A"); // a real link — no in-app tab/iframe component involved at all
    expect(link.getAttribute("href")).toBe("/api/knowledge-base/documents/doc-42/preview");
    expect(link.getAttribute("target")).toBe("_blank");
  });

  it("clicking the delete button (through the confirm dialog) does not also trigger the open link", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([{
      id: "doc-42", filename: "Report.pdf", file_type: "pdf", status: "ready",
      upload_date: "2026-08-12T00:00:00Z", source: "uploaded",
    }]);
    vi.mocked(api.deleteDocument).mockResolvedValue(undefined);
    renderSources();

    await screen.findByText("Report.pdf");
    fireEvent.click(screen.getByTitle("Delete this source"));
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    await waitFor(() => expect(api.deleteDocument).toHaveBeenCalledWith("doc-42"));
  });
});

describe("Sources — Upload Audio is enabled in the + Add Source menu and wired to uploadAudio", () => {
  it("menu > Upload Audio is no longer 'Coming soon', and picking a file uploads via uploadAudio (not uploadDocument)", async () => {
    const file = mp3File();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadAudio).mockResolvedValue({
      kind: "ok", document: {
        id: "aud-1", filename: file.name, file_type: "mp3", status: "processing",
        upload_date: "2026-08-12T00:00:00Z", source: "uploaded",
      },
    });
    renderSources();
    await screen.findByText("No sources yet.");

    fireEvent.click(screen.getByText("Add Source"));
    const audioItem = await screen.findByRole("menuitem", { name: /Upload Audio/i });
    expect((audioItem as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(audioItem);

    const audioInput = document.querySelector('input[type="file"][accept=".mp3,.wav,.m4a"]') as HTMLInputElement;
    expect(audioInput).toBeTruthy();
    fireEvent.change(audioInput, { target: { files: [file] } });

    await waitFor(() => expect(api.uploadAudio).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.uploadAudio).mock.calls[0][0]).toBe(file);
    expect(api.uploadDocument).not.toHaveBeenCalled();
  });

  it("dropping a real MP3 onto the drop zone also uploads via uploadAudio, same drag-and-drop path as documents", async () => {
    const file = mp3File();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadAudio).mockResolvedValue({
      kind: "ok", document: {
        id: "aud-2", filename: file.name, file_type: "mp3", status: "processing",
        upload_date: "2026-08-12T00:00:00Z", source: "uploaded",
      },
    });
    renderSources();
    await screen.findByText("No sources yet.");

    const zone = dropZone();
    dragEnter(zone, file);
    drop(zone, file);

    await waitFor(() => expect(api.uploadAudio).toHaveBeenCalledTimes(1));
    expect(api.uploadDocument).not.toHaveBeenCalled();
  });
});

describe("Sources list — an audio row shows a distinct mic icon, everything else identical", () => {
  it("only the audio row's icon wrapper is titled 'Audio'", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([
      { id: "doc-1", filename: "report.pdf", file_type: "pdf", status: "ready", upload_date: "2026-08-12T00:00:00Z", source: "uploaded" },
      { id: "aud-1", filename: "recording.mp3", file_type: "mp3", status: "ready", upload_date: "2026-08-12T00:00:00Z", source: "uploaded" },
    ]);
    renderSources();
    await screen.findByText("report.pdf");
    await screen.findByText("recording.mp3");

    expect(document.querySelectorAll('span[title="Audio"]').length).toBe(1);

    // Clicking still opens the same preview endpoint by id — audio isn't a special-cased link.
    const audioLink = screen.getByText("recording.mp3");
    expect(audioLink.getAttribute("href")).toBe("/api/knowledge-base/documents/aud-1/preview");
    expect(audioLink.getAttribute("target")).toBe("_blank");
  });
});

describe("Sources — Upload Video is enabled in the + Add Source menu and wired to uploadVideo (COR-21)", () => {
  it("menu > Upload Video is no longer 'Coming soon', and picking a file uploads via uploadVideo (not uploadDocument/uploadAudio)", async () => {
    const file = mp4File();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadVideo).mockResolvedValue({
      kind: "ok", document: {
        id: "vid-1", filename: file.name, file_type: "mp4", status: "processing",
        upload_date: "2026-08-13T00:00:00Z", source: "uploaded",
      },
    });
    renderSources();
    await screen.findByText("No sources yet.");

    fireEvent.click(screen.getByText("Add Source"));
    const videoItem = await screen.findByRole("menuitem", { name: /Upload Video/i });
    expect((videoItem as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(videoItem);

    const videoInput = document.querySelector('input[type="file"][accept=".mp4,.mov"]') as HTMLInputElement;
    expect(videoInput).toBeTruthy();
    fireEvent.change(videoInput, { target: { files: [file] } });

    await waitFor(() => expect(api.uploadVideo).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.uploadVideo).mock.calls[0][0]).toBe(file);
    expect(api.uploadDocument).not.toHaveBeenCalled();
    expect(api.uploadAudio).not.toHaveBeenCalled();
  });

  it("dropping a real MP4 onto the drop zone also uploads via uploadVideo, same drag-and-drop path as documents/audio", async () => {
    const file = mp4File();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadVideo).mockResolvedValue({
      kind: "ok", document: {
        id: "vid-2", filename: file.name, file_type: "mp4", status: "processing",
        upload_date: "2026-08-13T00:00:00Z", source: "uploaded",
      },
    });
    renderSources();
    await screen.findByText("No sources yet.");

    const zone = dropZone();
    dragEnter(zone, file);
    drop(zone, file);

    await waitFor(() => expect(api.uploadVideo).toHaveBeenCalledTimes(1));
    expect(api.uploadDocument).not.toHaveBeenCalled();
    expect(api.uploadAudio).not.toHaveBeenCalled();
  });
});

describe("Sources list — a video row shows a distinct video icon, everything else identical", () => {
  it("only the video row's icon wrapper is titled 'Video', and it links to the same preview endpoint", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([
      { id: "doc-1", filename: "report.pdf", file_type: "pdf", status: "ready", upload_date: "2026-08-13T00:00:00Z", source: "uploaded" },
      { id: "aud-1", filename: "recording.mp3", file_type: "mp3", status: "ready", upload_date: "2026-08-13T00:00:00Z", source: "uploaded" },
      { id: "vid-1", filename: "clip.mp4", file_type: "mp4", status: "ready", upload_date: "2026-08-13T00:00:00Z", source: "uploaded" },
    ]);
    renderSources();
    await screen.findByText("report.pdf");
    await screen.findByText("recording.mp3");
    await screen.findByText("clip.mp4");

    expect(document.querySelectorAll('span[title="Audio"]').length).toBe(1);
    expect(document.querySelectorAll('span[title="Video"]').length).toBe(1);

    // Clicking still opens the same preview endpoint by id — video isn't a special-cased link.
    const videoLink = screen.getByText("clip.mp4");
    expect(videoLink.getAttribute("href")).toBe("/api/knowledge-base/documents/vid-1/preview");
    expect(videoLink.getAttribute("target")).toBe("_blank");
  });
});

describe("Sources — duplicate-upload detection (content hash, not filename)", () => {
  const EXISTING = { id: "doc-existing", filename: "Old_Report.pdf", file_type: "pdf", status: "ready" as const, upload_date: "2026-08-10T00:00:00Z", source: "uploaded" as const };

  it("uploading a byte-identical file shows the replace/keep-existing prompt with the correct existing filename, and does not refresh the list", async () => {
    const file = pdfFile();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadDocument).mockResolvedValue({ kind: "duplicate", existing: EXISTING });
    renderSources();
    await screen.findByText("No sources yet.");

    fireEvent.change(document.querySelector('input[type="file"]:not([accept*="mp3"])') as HTMLInputElement, { target: { files: [file] } });

    expect(await screen.findByText(/already exists in your Sources as/)).toBeTruthy();
    expect(screen.getByText(/Old_Report\.pdf/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Replace" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Keep existing" })).toBeTruthy();
    // No silent processing — listDocuments was only ever called by the initial mount refresh.
    expect(api.listDocuments).toHaveBeenCalledTimes(1);
  });

  it("'Replace' resubmits the same file with replaceId, then refreshes the list", async () => {
    const file = pdfFile();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadDocument).mockResolvedValueOnce({ kind: "duplicate", existing: EXISTING });
    renderSources();
    await screen.findByText("No sources yet.");
    fireEvent.change(document.querySelector('input[type="file"]:not([accept*="mp3"])') as HTMLInputElement, { target: { files: [file] } });
    await screen.findByText(/already exists in your Sources as/);

    vi.mocked(api.uploadDocument).mockResolvedValueOnce({
      kind: "ok", document: { id: "doc-new", filename: file.name, file_type: "pdf", status: "processing", upload_date: "2026-08-12T00:00:00Z", source: "uploaded" },
    });
    vi.mocked(api.listDocuments).mockResolvedValue([
      { id: "doc-new", filename: file.name, file_type: "pdf", status: "ready", upload_date: "2026-08-12T00:00:00Z", source: "uploaded" },
    ]);
    fireEvent.click(screen.getByRole("button", { name: "Replace" }));

    await waitFor(() => expect(api.uploadDocument).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.uploadDocument).mock.calls[1][0]).toBe(file);
    expect(vi.mocked(api.uploadDocument).mock.calls[1][1]).toEqual({ replaceId: "doc-existing" });
    expect(screen.queryByText(/already exists in your Sources as/)).toBeNull();
    expect(await screen.findByText(file.name)).toBeTruthy();
  });

  it("'Keep existing' discards the upload attempt with no further backend call", async () => {
    const file = pdfFile();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadDocument).mockResolvedValueOnce({ kind: "duplicate", existing: EXISTING });
    renderSources();
    await screen.findByText("No sources yet.");
    fireEvent.change(document.querySelector('input[type="file"]:not([accept*="mp3"])') as HTMLInputElement, { target: { files: [file] } });
    await screen.findByText(/already exists in your Sources as/);

    fireEvent.click(screen.getByRole("button", { name: "Keep existing" }));

    expect(screen.queryByText(/already exists in your Sources as/)).toBeNull();
    expect(api.uploadDocument).toHaveBeenCalledTimes(1); // no second call — nothing was resubmitted
    expect(api.listDocuments).toHaveBeenCalledTimes(1); // no refresh — nothing changed server-side
  });
});

describe("Sources drop zone — drag-and-drop reuses the click-upload flow", () => {
  it.each([
    ["PDF", pdfFile],
    ["DOCX", docxFile],
    ["PPTX", pptxFile],
    ["XLSX", xlsxFile],
  ])("dropping a real %s file uploads via documentsApi.uploadDocument and lands as 'ready'", async (label, makeFile) => {
    const file = makeFile();
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    vi.mocked(api.uploadDocument).mockResolvedValue({
      kind: "ok", document: {
        id: "doc-1", filename: file.name, file_type: label.toLowerCase(), status: "ready",
        upload_date: "2026-08-10T00:00:00Z", source: "uploaded",
      },
    });
    renderSources();
    await screen.findByText("No sources yet.");

    // after a successful upload, refresh() lists the doc back as ready — same as click-upload
    vi.mocked(api.listDocuments).mockResolvedValue([{
      id: "doc-1", filename: file.name, file_type: label.toLowerCase(), status: "ready",
      upload_date: "2026-08-10T00:00:00Z", source: "uploaded",
    }]);

    const zone = dropZone();
    dragEnter(zone, file);
    drop(zone, file);

    await waitFor(() => expect(api.uploadDocument).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.uploadDocument).mock.calls[0][0]).toBe(file);
    expect(await screen.findByText(file.name)).toBeTruthy();
    expect(await screen.findByText("ready")).toBeTruthy();
  });

  it("shows a highlighted state while a file is dragged over, which clears on drag-leave without a drop", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    renderSources();
    await screen.findByText("No sources yet.");
    const zone = dropZone();

    expect(screen.getByText(/Add sources here/)).toBeTruthy();
    dragEnter(zone, pdfFile());
    expect(await screen.findByText(/Drop to upload/)).toBeTruthy(); // highlight text swap = the visual state

    dragLeave(zone);
    expect(await screen.findByText(/Add sources here/)).toBeTruthy(); // reverted — no drop occurred
    expect(api.uploadDocument).not.toHaveBeenCalled();
  });

  it("rejects an unsupported dropped file type with a clear message, without calling uploadDocument", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([]);
    renderSources();
    await screen.findByText("No sources yet.");
    const zone = dropZone();

    dragEnter(zone, zipFile());
    drop(zone, zipFile());

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/Unsupported file type/);
    expect(alert.textContent).toMatch(/PDF, DOCX, PPTX, XLSX/);
    expect(api.uploadDocument).not.toHaveBeenCalled();
  });
});
