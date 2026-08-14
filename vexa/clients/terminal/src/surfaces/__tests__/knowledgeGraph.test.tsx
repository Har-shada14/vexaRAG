/** Graph — the hybrid knowledge graph's click-through browser (COR-10 §4). Drives the "Graph
 *  home" -> entity-detail -> breadcrumb-back navigation, the "All X" searchable/paginated list
 *  views (including the facts state filter), and the Review queue / inline-resolve confirm/reject
 *  flows against a mocked knowledgeGraphApi, mirroring workspaceManage.test.tsx's own
 *  conventions. */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as api from "../knowledgeGraphApi";

vi.mock("../knowledgeGraphApi", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../knowledgeGraphApi")>()),
  graphHome: vi.fn(),
  graphPerson: vi.fn(),
  graphMeeting: vi.fn(),
  graphProject: vi.fn(),
  factsReview: vi.fn(),
  resolveFact: vi.fn(),
}));

import { registry } from "../../contributions";
import "../knowledgeGraph"; // registers the "knowledgeGraph" tab kind

const renderGraph = () => {
  const Comp = registry.tabComponent("knowledgeGraph")!;
  return render(<Comp id="board:knowledgeGraph" params={{}} active />);
};

const PERSON = { person_id: "p-neha", name: "Neha", email: "neha@example.com", meeting_count: 1, action_item_count: 0 };
const MEETING = { meeting_id: "m1", title: "Q3 Budget Review", date: "2026-07-30T00:00:00Z", platform: "google_meet", project_id: null, attendee_count: 0 };
const PROJECT = { project_id: "proj1", name: "Client Onboarding" };
const LINKED_FACT = {
  fact_id: "f-linked", subject_text: "Client Onboarding", relationship: "owned_by", object_text: "Enterprise Team",
  source_document_id: "doc1", confidence_score: 0.96, state: "linked" as const, linked_entity_type: "project" as const,
  linked_entity_id: "proj1", created_at: "2026-08-01T00:00:00Z", source_filename: "Client_Onboarding_Charter.pdf",
};
const REVIEW_FACT = {
  ...LINKED_FACT, fact_id: "f-review", subject_text: "the onboarding project", state: "review" as const, confidence_score: 0.62,
};
const UNLINKED_FACT = {
  ...LINKED_FACT, fact_id: "f-unlinked", subject_text: "printer on 3rd floor", relationship: "needs", object_text: "toner",
  state: "unlinked" as const, confidence_score: 0.08, linked_entity_type: null, linked_entity_id: null,
};
const HOME_EMPTY = { people: [], meetings: [], projects: [], facts: [] };

afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("Graph home", () => {
  it("shows honest empty states when nothing has been ingested yet", async () => {
    vi.mocked(api.graphHome).mockResolvedValue(HOME_EMPTY);
    renderGraph();
    expect(await screen.findByText(/No people yet/)).toBeTruthy();
    expect(screen.getByText(/No meetings ingested yet/)).toBeTruthy();
    expect(screen.getByText(/No projects yet/)).toBeTruthy();
    expect(screen.getByText(/No facts extracted yet/)).toBeTruthy();
  });

  it("lists real people/meetings/projects as chips, and facts badged by state", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ people: [PERSON], meetings: [MEETING], projects: [PROJECT], facts: [LINKED_FACT] });
    renderGraph();
    expect(await screen.findByText("Neha")).toBeTruthy();
    expect(screen.getByText("Q3 Budget Review")).toBeTruthy();
    expect(screen.getByText("Client Onboarding")).toBeTruthy();
    expect(screen.getByText(/linked · 96%/)).toBeTruthy();
  });

  it("shows the pending review count on the Review queue button, derived from home facts", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, facts: [REVIEW_FACT, LINKED_FACT] });
    renderGraph();
    expect(await screen.findByText("⏳ Review queue (1)")).toBeTruthy();
  });

  it("always offers a 'see all' entry for each section, even with just one record", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ people: [PERSON], meetings: [MEETING], projects: [PROJECT], facts: [LINKED_FACT] });
    renderGraph();
    expect(await screen.findAllByText(/See all 1 →/)).toHaveLength(4); // people, meetings, projects, facts
  });
});

describe("Graph navigation", () => {
  it("person view shows ONLY Attended + Assigned action items — no Has met with / Decisions, per the approved design", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, people: [PERSON] });
    vi.mocked(api.graphPerson).mockResolvedValue({
      person: PERSON, meetings: [MEETING],
      co_attendees: [{ person_id: "p-harsh", name: "Harsh", email: "harsh@example.com" }],
      decisions: [{ decision_id: "d1", meeting_id: "m1", project_id: null, text: "Some decision", source_type: "meeting" }],
      action_items: [],
    });
    renderGraph();

    fireEvent.click(await screen.findByText("Neha"));
    await waitFor(() => expect(api.graphPerson).toHaveBeenCalledWith("p-neha"));
    expect(await screen.findByText("Attended")).toBeTruthy();
    expect(await screen.findByText("Assigned action items")).toBeTruthy();
    expect(screen.queryByText("Has met with")).toBeNull();
    expect(screen.queryByText("Harsh")).toBeNull(); // co-attendee data was returned but must not render
    expect(screen.queryByText("Some decision")).toBeNull(); // decision data was returned but must not render

    fireEvent.click(screen.getByText("Graph home"));
    await waitFor(() => expect(screen.queryByText("Attended")).toBeNull());
    expect(await screen.findByText(/🗂 People/)).toBeTruthy(); // back on the home view
  });

  it("meeting view shows the same honest empty-attendee copy used elsewhere, plus an empty generic-facts section", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, meetings: [MEETING] });
    vi.mocked(api.graphMeeting).mockResolvedValue({ meeting: MEETING, project: null, attendees: [], decisions: [], action_items: [] });
    renderGraph();

    fireEvent.click(await screen.findByText("Q3 Budget Review"));
    await waitFor(() => expect(api.graphMeeting).toHaveBeenCalledWith("m1"));
    expect(await screen.findByText(/No attendee data for this meeting/)).toBeTruthy();
    expect(screen.getByText(/Not tagged/)).toBeTruthy();
    expect(screen.getByText("Generic facts mentioning this meeting")).toBeTruthy();
    expect(screen.getByText(/None yet — same rule as projects/)).toBeTruthy();
  });

  it("meeting view surfaces a confidently-linked fact that references this meeting", async () => {
    const meetingFact = { ...LINKED_FACT, fact_id: "f-meeting", linked_entity_type: "meeting" as const, linked_entity_id: "m1" };
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, meetings: [MEETING], facts: [meetingFact] });
    vi.mocked(api.graphMeeting).mockResolvedValue({ meeting: MEETING, project: null, attendees: [], decisions: [], action_items: [] });
    renderGraph();

    fireEvent.click(await screen.findByText("Q3 Budget Review"));
    await waitFor(() => expect(api.graphMeeting).toHaveBeenCalledWith("m1"));
    expect(await screen.findByText(/Client Onboarding → owned_by → Enterprise Team/)).toBeTruthy();
  });

  it("meeting view caps attendees at 10 with a '+N more' note", async () => {
    const attendees = Array.from({ length: 12 }, (_, i) => ({ person_id: `p${i}`, name: `Person ${i}`, email: `p${i}@example.com` }));
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, meetings: [MEETING] });
    vi.mocked(api.graphMeeting).mockResolvedValue({ meeting: MEETING, project: null, attendees, decisions: [], action_items: [] });
    renderGraph();

    fireEvent.click(await screen.findByText("Q3 Budget Review"));
    await waitFor(() => expect(api.graphMeeting).toHaveBeenCalledWith("m1"));
    expect(await screen.findByText("Person 0")).toBeTruthy();
    expect(screen.queryByText("Person 11")).toBeNull(); // beyond the cap
    expect(screen.getByText("+2 more attendees")).toBeTruthy();
  });

  it("project view shows linked facts labeled as coming from documents", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, projects: [PROJECT] });
    vi.mocked(api.graphProject).mockResolvedValue({ project: PROJECT, meetings: [], decisions: [], action_items: [], linked_facts: [LINKED_FACT] });
    renderGraph();

    fireEvent.click(await screen.findByText("Client Onboarding"));
    await waitFor(() => expect(api.graphProject).toHaveBeenCalledWith("proj1"));
    expect(await screen.findByText("🔗 Linked generic facts — from documents")).toBeTruthy();
    expect(screen.getByText(/Client Onboarding → owned_by → Enterprise Team/)).toBeTruthy();
  });
});

describe("All X list views", () => {
  it("All People: searchable and paginated at 12/page, showing the display-only counts", async () => {
    const people = Array.from({ length: 13 }, (_, i) => ({
      person_id: `p${i}`, name: `Person ${i}`, email: `p${i}@example.com`, meeting_count: i, action_item_count: 0,
    }));
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, people });
    renderGraph();

    fireEvent.click(await screen.findByText(/See all 13 →/));
    expect(await screen.findByText(/13 total\. Searchable and paginated/)).toBeTruthy();
    expect(screen.getByText("Person 0")).toBeTruthy();
    expect(screen.getByText("0 meetings, 0 tasks")).toBeTruthy();
    expect(screen.queryByText("Person 12")).toBeNull(); // page 2, not shown yet
    expect(screen.getByText("Showing 1 to 12 of 13")).toBeTruthy();

    fireEvent.click(screen.getByText("2")); // page button
    expect(await screen.findByText("Person 12")).toBeTruthy();
    expect(screen.queryByText("Person 0")).toBeNull();

    fireEvent.change(screen.getByPlaceholderText("Search people…"), { target: { value: "Person 5" } });
    expect(await screen.findByText("Person 5")).toBeTruthy();
    expect(screen.queryByText("Person 0")).toBeNull();
  });

  it("All Meetings: shows attendee count and project name, searchable", async () => {
    const meetings = [
      { ...MEETING, meeting_id: "m1", title: "Q3 Budget Review", attendee_count: 3, project_id: "proj1" },
      { ...MEETING, meeting_id: "m2", title: "Weekly Standup", attendee_count: 8, project_id: null },
    ];
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, meetings, projects: [PROJECT] });
    renderGraph();

    fireEvent.click(await screen.findByText(/See all 2 →/));
    expect(await screen.findByText(/2 total\. Searchable and paginated/)).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy(); // attendee count cell for m1
    expect(screen.getByText("Client Onboarding")).toBeTruthy(); // resolved project name
    expect(screen.getByText("Not tagged")).toBeTruthy();

    fireEvent.change(screen.getByPlaceholderText("Search meetings…"), { target: { value: "standup" } });
    expect(await screen.findByText("Weekly Standup")).toBeTruthy();
    expect(screen.queryByText("Q3 Budget Review")).toBeNull();
  });

  it("All Projects: search + pagination work even at a small count", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, projects: [PROJECT, { project_id: "proj2", name: "Internal Ops" }] });
    renderGraph();

    fireEvent.click(await screen.findByText(/See all 2 →/));
    expect(await screen.findByText(/2 total\. Searchable and paginated/)).toBeTruthy();
    expect(screen.getByText("Showing 1 to 2 of 2")).toBeTruthy();

    fireEvent.change(screen.getByPlaceholderText("Search projects…"), { target: { value: "ops" } });
    expect(await screen.findByText("Internal Ops")).toBeTruthy();
    expect(screen.queryByText("Client Onboarding")).toBeNull();
  });

  it("All Facts: state filter buttons isolate the review queue and reset to page 1", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, facts: [LINKED_FACT, REVIEW_FACT, UNLINKED_FACT] });
    renderGraph();

    fireEvent.click(await screen.findByText(/See all 3 →/));
    expect(await screen.findByText(/3 total\. Searchable and paginated/)).toBeTruthy();
    expect(screen.getByText(/Client Onboarding → owned_by → Enterprise Team/)).toBeTruthy();
    expect(screen.getByText(/the onboarding project/)).toBeTruthy();
    expect(screen.getByText(/printer on 3rd floor/)).toBeTruthy();
    // Source column shows the same filename Sources would — server-resolved, not re-derived here.
    expect(screen.getAllByText("Client_Onboarding_Charter.pdf").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByText("review"));
    expect(await screen.findByText(/the onboarding project/)).toBeTruthy();
    expect(screen.queryByText(/printer on 3rd floor/)).toBeNull();
    expect(screen.queryByText(/Client Onboarding → owned_by/)).toBeNull();

    fireEvent.change(screen.getByPlaceholderText("Search facts…"), { target: { value: "nothing matches this" } });
    expect(await screen.findByText(/No facts match/)).toBeTruthy();
  });
});

describe("Resolving a review fact from its own detail page", () => {
  it("shows confirm/reject actions for a review-state fact and links it on confirm", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, projects: [PROJECT], facts: [REVIEW_FACT] });
    vi.mocked(api.resolveFact).mockResolvedValue({ ...REVIEW_FACT, state: "linked" });
    renderGraph();

    fireEvent.click(await screen.findByText(/the onboarding project → owned_by/));
    expect(await screen.findByText("Resolve this guess")).toBeTruthy();
    expect(screen.getByText(/Did you mean/)).toBeTruthy();

    fireEvent.click(screen.getByText("✓ Yes, link it"));
    await waitFor(() => expect(api.resolveFact).toHaveBeenCalledWith("f-review", true));
    expect(await screen.findByText(/AUTO-LINKED/)).toBeTruthy();
    expect(screen.queryByText("Resolve this guess")).toBeNull(); // no longer pending review
  });

  it("has no resolve actions for an already-linked fact", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, facts: [LINKED_FACT] });
    renderGraph();

    fireEvent.click(await screen.findByText(/Client Onboarding → owned_by → Enterprise Team/));
    expect(await screen.findByText(/AUTO-LINKED/)).toBeTruthy();
    expect(screen.queryByText("Resolve this guess")).toBeNull();
    // Same filename Sources would show for this document — not the raw document id.
    expect(screen.getByText(/Client_Onboarding_Charter\.pdf/)).toBeTruthy();
  });
});

describe("Review queue", () => {
  it("opens from the header button, lists pending facts with source + guessed match, and confirm links it", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, facts: [REVIEW_FACT] });
    vi.mocked(api.factsReview).mockResolvedValue([
      { ...REVIEW_FACT, source_filename: "Vendor_Contract.pdf", guessed_match_name: "Client Onboarding" },
    ]);
    vi.mocked(api.resolveFact).mockResolvedValue({ ...REVIEW_FACT, state: "linked" });
    renderGraph();

    fireEvent.click(await screen.findByText("⏳ Review queue (1)"));
    expect(await screen.findByText("Review Queue")).toBeTruthy();
    expect(await screen.findByText("Vendor_Contract.pdf")).toBeTruthy();
    expect(screen.getByText(/did you mean/)).toBeTruthy();

    // resolving triggers a home refresh too (pending count should re-derive)
    vi.mocked(api.graphHome).mockResolvedValue(HOME_EMPTY);
    fireEvent.click(screen.getByText("✓ Yes, link it"));
    await waitFor(() => expect(api.resolveFact).toHaveBeenCalledWith("f-review", true));
    await waitFor(() => expect(screen.queryByText("Vendor_Contract.pdf")).toBeNull());
  });

  it("shows the mockup's own empty-queue copy when nothing is pending", async () => {
    vi.mocked(api.graphHome).mockResolvedValue(HOME_EMPTY);
    vi.mocked(api.factsReview).mockResolvedValue([]);
    renderGraph();

    fireEvent.click(await screen.findByText("⏳ Review queue"));
    expect(await screen.findByText(/Nothing pending/)).toBeTruthy();
  });

  it("reject unlinks without navigating anywhere odd, and reports a failure if the API call fails", async () => {
    vi.mocked(api.graphHome).mockResolvedValue({ ...HOME_EMPTY, facts: [REVIEW_FACT] });
    vi.mocked(api.factsReview).mockResolvedValue([
      { ...REVIEW_FACT, source_filename: null, guessed_match_name: "Client Onboarding" },
    ]);
    vi.mocked(api.resolveFact).mockRejectedValue(new Error("network error"));
    renderGraph();

    fireEvent.click(await screen.findByText("⏳ Review queue (1)"));
    await screen.findByText(/did you mean/);
    fireEvent.click(screen.getByText("✗ No, leave unlinked"));
    await waitFor(() => expect(api.resolveFact).toHaveBeenCalledWith("f-review", false));
    expect(await screen.findByRole("alert")).toBeTruthy(); // failure surfaced, not swallowed
  });
});
