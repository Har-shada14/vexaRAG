/** Behavioral test for the per-meeting consent chip (src/surfaces/consent.tsx).
 *
 *  Verifies the chip renders the real status returned by /api/consent/{meetingId}, opens the
 *  Allow/Deny dialog on click, and that choosing a decision POSTs it and re-renders the chip
 *  from the response — without ever touching Vexa's own kg/ workspace endpoints.
 */
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, cleanup, fireEvent, waitFor } from "@testing-library/react";
import { ConsentChip } from "../consent";

const NATIVE = "abc-defg-hij";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("ConsentChip — status fetch and rendering", () => {
  it("renders 'Consent needed' when no decision exists yet", async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ meeting_id: NATIVE, status: "needed" }) }) as Response) as unknown as typeof fetch;
    render(<ConsentChip native={NATIVE} />);
    expect(await screen.findByRole("button", { name: "Consent needed" })).toBeTruthy();
  });

  it("renders 'Consent: Allowed' when granted", async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ meeting_id: NATIVE, status: "granted", decided_at: "2026-07-30T12:00:00Z" }) }) as Response) as unknown as typeof fetch;
    render(<ConsentChip native={NATIVE} />);
    expect(await screen.findByRole("button", { name: "Consent: Allowed" })).toBeTruthy();
  });

  it("renders 'Consent: Denied' when denied", async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ meeting_id: NATIVE, status: "denied" }) }) as Response) as unknown as typeof fetch;
    render(<ConsentChip native={NATIVE} />);
    expect(await screen.findByRole("button", { name: "Consent: Denied" })).toBeTruthy();
  });

  it("clicking the chip opens the Allow/Deny dialog", async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ meeting_id: NATIVE, status: "needed" }) }) as Response) as unknown as typeof fetch;
    render(<ConsentChip native={NATIVE} />);
    fireEvent.click(await screen.findByRole("button", { name: "Consent needed" }));
    expect(screen.getByRole("dialog", { name: "Meeting data-processing consent" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Allow" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Deny" })).toBeTruthy();
  });

  it("choosing Allow POSTs the decision and re-renders as granted", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    globalThis.fetch = vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (!init || init.method === undefined) return { ok: true, json: async () => ({ meeting_id: NATIVE, status: "needed" }) } as Response;
      return { ok: true, json: async () => ({ meeting_id: NATIVE, status: "granted", decided_at: "2026-07-30T12:00:00Z" }) } as Response;
    }) as unknown as typeof fetch;

    render(<ConsentChip native={NATIVE} />);
    fireEvent.click(await screen.findByRole("button", { name: "Consent needed" }));
    fireEvent.click(screen.getByRole("button", { name: "Allow" }));

    await waitFor(() => expect(screen.getByRole("button", { name: "Consent: Allowed" })).toBeTruthy());
    const postCall = calls.find((c) => c.init?.method === "POST");
    expect(postCall?.url).toBe(`/api/consent/${NATIVE}`);
    expect(JSON.parse(postCall!.init!.body as string)).toEqual({ decision: "allow" });
  });
});
