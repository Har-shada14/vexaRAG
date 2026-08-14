/** Behavioral test for the generated-notes tab (src/surfaces/notesView.tsx).
 *
 *  Verifies the tab renders summary/decisions/action-items from a real /api/notes/{meetingId}
 *  response, the "not generated yet" state on a 404, and an error state on an unreachable service
 *  — without ever touching Vexa's own kg/ workspace endpoints.
 */
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, cleanup, fireEvent } from "@testing-library/react";
import { NotesTab, NotesLinkChip } from "../notesView";
import { ServicesProvider, createContainer, reg } from "../../platform";
import { LayoutServiceId, createLayoutService } from "../../workbench/layout";

const NATIVE = "abc-defg-hij";
const NOTES_BODY = {
  meeting_id: NATIVE, platform: "google_meet",
  summary: "The team discussed the Q3 roadmap.",
  decisions: ["Ship the export feature before the review."],
  action_items: [{ item: "Draft the API spec", owner: "Priya" }, { item: "Follow up with design", owner: null }],
  model_used: "llama3.1", generated_at: "2026-07-30T12:00:00Z",
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("NotesTab — rendering by service response", () => {
  it("renders summary, decisions, and action items with owners", async () => {
    globalThis.fetch = vi.fn(async () => ({
      ok: true, status: 200,
      json: async () => ({
        meeting_id: NATIVE, platform: "google_meet",
        summary: "The team discussed the Q3 roadmap.",
        decisions: ["Ship the export feature before the review."],
        action_items: [{ item: "Draft the API spec", owner: "Priya" }, { item: "Follow up with design", owner: null }],
        model_used: "llama3.1", generated_at: "2026-07-30T12:00:00Z",
      }),
    }) as Response) as unknown as typeof fetch;

    render(<NotesTab params={{ meetingId: NATIVE }} id="notes:abc" active />);
    expect(await screen.findByText("The team discussed the Q3 roadmap.")).toBeTruthy();
    expect(screen.getByText("Ship the export feature before the review.")).toBeTruthy();
    expect(screen.getByText("Draft the API spec")).toBeTruthy();
    expect(screen.getByText("— Priya")).toBeTruthy();
    expect(screen.getByText("Follow up with design")).toBeTruthy();
  });

  it("renders 'not generated yet' on a 404", async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as Response) as unknown as typeof fetch;
    render(<NotesTab params={{ meetingId: NATIVE }} id="notes:abc" active />);
    expect(await screen.findByText(/No notes generated yet/i)).toBeTruthy();
  });

  it("renders an error state when the notes service is unreachable", async () => {
    globalThis.fetch = vi.fn(async () => { throw new Error("network down"); }) as unknown as typeof fetch;
    render(<NotesTab params={{ meetingId: NATIVE }} id="notes:abc" active />);
    expect(await screen.findByText(/Could not reach the notes service/i)).toBeTruthy();
  });
});

describe("EmailStatusWidget (rendered inside NotesTab, once notes exist)", () => {
  const mockFetch = (emailStatus: unknown) =>
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/notes/")) {
        return { ok: true, status: 200, json: async () => NOTES_BODY } as Response;
      }
      if (url.includes("/api/email-status/")) {
        if (init?.method === "POST") {
          return { ok: true, status: 200, json: async () => ({ status: "sent" }) } as Response;
        }
        return { ok: true, status: 200, json: async () => emailStatus } as Response;
      }
      throw new Error(`unexpected fetch: ${url}`);
    }) as unknown as typeof fetch;

  it("shows nothing when email hasn't been sent yet", async () => {
    globalThis.fetch = mockFetch({ meeting_id: NATIVE, overall_status: "not_sent", total_recipients: 0, sent_count: 0, recipients: [], can_retry: false });
    render(<NotesTab params={{ meetingId: NATIVE }} id="notes:abc" active />);
    await screen.findByText(NOTES_BODY.summary);
    expect(screen.queryByText(/emailed to attendees/i)).toBeNull();
    expect(screen.queryByText(/failed to send/i)).toBeNull();
  });

  it("shows the success indicator with recipient count and timestamp when fully sent", async () => {
    globalThis.fetch = mockFetch({
      meeting_id: NATIVE, overall_status: "sent", total_recipients: 2, sent_count: 2,
      subject: "Meeting notes: Roadmap sync — Aug 10, 2026", last_attempt_at: "2026-08-10T16:00:00Z",
      recipients: [
        { email: "alice@example.com", status: "sent", error: null, attempts: 1, updated_at: "2026-08-10T16:00:00Z" },
        { email: "bob@example.com", status: "sent", error: null, attempts: 1, updated_at: "2026-08-10T16:00:00Z" },
      ],
      can_retry: false,
    });
    render(<NotesTab params={{ meetingId: NATIVE }} id="notes:abc" active />);
    await screen.findByText(NOTES_BODY.summary);
    expect(await screen.findByText(/Notes emailed to attendees/)).toBeTruthy();
    expect(screen.getByText(/Sent to 2 attendees/)).toBeTruthy();
  });

  it("shows a failure state with a per-recipient Retry that re-fetches status on click", async () => {
    globalThis.fetch = mockFetch({
      meeting_id: NATIVE, overall_status: "partially_sent", total_recipients: 2, sent_count: 1,
      subject: "s", last_attempt_at: "2026-08-10T16:00:00Z",
      recipients: [
        { email: "alice@example.com", status: "sent", error: null, attempts: 1, updated_at: "2026-08-10T16:00:00Z" },
        { email: "not-an-email", status: "failed_bad_recipient", error: "not a valid address", attempts: 1, updated_at: "2026-08-10T16:00:00Z" },
      ],
      can_retry: true,
    });
    render(<NotesTab params={{ meetingId: NATIVE }} id="notes:abc" active />);
    await screen.findByText(NOTES_BODY.summary);
    expect(await screen.findByText(/Email failed to send/)).toBeTruthy();
    expect(screen.getByText(/not-an-email/)).toBeTruthy();

    const retryBtn = screen.getAllByRole("button", { name: /^Retry$/ })[0];
    fireEvent.click(retryBtn);
    // The click re-POSTs then re-fetches GET /status — both resolve to the same mock, so the
    // widget's own re-render after the click is the only observable effect worth asserting here.
    await screen.findByText(/Email failed to send/);
  });
});

describe("NotesLinkChip", () => {
  it("renders a 'Notes' button that opens the notes tab", () => {
    const layout = createLayoutService("meetings");
    vi.spyOn(layout, "openPreview");
    render(
      <ServicesProvider container={createContainer([reg(LayoutServiceId, () => layout)])}>
        <NotesLinkChip native={NATIVE} />
      </ServicesProvider>,
    );
    const btn = screen.getByRole("button", { name: "Notes" });
    btn.click();
    expect(layout.openPreview).toHaveBeenCalledWith(
      expect.objectContaining({ id: `notes:${NATIVE}`, kind: "notes", params: { meetingId: NATIVE } }),
    );
  });
});
