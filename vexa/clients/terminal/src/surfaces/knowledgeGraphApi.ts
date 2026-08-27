/** Data-access for the Graph surface — thin, typed calls to the /api/knowledge-graph routes
 *  (SoC: the surface renders, this module fetches, same convention as documentsApi.ts). Mirrors
 *  custom-backend/knowledge-graph's own app/schemas.py shapes. */
import { getJson } from "./apiClient";

export interface Person {
  person_id: string;
  name: string | null;
  // Nullable: a bot-observed-only person (a name the bot read off the meeting UI, e.g. Teams'
  // roster, with no calendar invite involved at all) has no email — the platform UI never gives
  // the bot one. See custom-backend/knowledge-graph's models.py::Person docstring.
  email: string | null;
}

// `GraphHome.people` items only — decorated with display-only counts computed server-side in
// `graph_home()` (custom-backend/knowledge-graph's PersonSummaryOut). Not present on `Person`
// objects returned from other endpoints (person detail, co-attendees, etc.).
export interface PersonSummary extends Person {
  meeting_count: number;
  action_item_count: number;
}

export interface Meeting {
  meeting_id: string;
  title: string | null;
  date: string | null;
  platform: string | null;
  project_id: string | null;
}

// `GraphHome.meetings` items only — decorated with a display-only attendee count computed
// server-side in `graph_home()` (custom-backend/knowledge-graph's MeetingSummaryOut). Not
// present on `Meeting` objects returned from other endpoints (meeting detail, etc.).
export interface MeetingSummary extends Meeting {
  attendee_count: number;
}

export interface ActionItemWithMeeting {
  item_id: string;
  meeting_id: string | null;
  project_id: string | null;
  text: string;
  assigned_person_id: string | null;
  due_date: string | null;
  source_type: string;
  meeting_title: string | null;
  meeting_date: string | null;
}

export interface Decision {
  decision_id: string;
  meeting_id: string | null;
  project_id: string | null;
  text: string;
  source_type: string;
}

export interface ActionItem {
  item_id: string;
  meeting_id: string | null;
  project_id: string | null;
  text: string;
  assigned_person_id: string | null;
  due_date: string | null;
  source_type: string;
}

export interface MeetingDetail {
  meeting: Meeting;
  attendees: Person[];
  decisions: Decision[];
  action_items: ActionItem[];
}

export async function listPeople(): Promise<Person[]> {
  return getJson<Person[]>("/api/knowledge-graph/people", { cache: "no-store" });
}

export async function personActionItems(personId: string): Promise<ActionItemWithMeeting[]> {
  return getJson<ActionItemWithMeeting[]>(`/api/knowledge-graph/people/${encodeURIComponent(personId)}/action-items`, { cache: "no-store" });
}

export async function listMeetings(): Promise<Meeting[]> {
  return getJson<Meeting[]>("/api/knowledge-graph/meetings", { cache: "no-store" });
}

export async function meetingDetail(meetingId: string): Promise<MeetingDetail> {
  return getJson<MeetingDetail>(`/api/knowledge-graph/meetings/${encodeURIComponent(meetingId)}`, { cache: "no-store" });
}

// ── the hybrid graph's /graph/* surface — the click-through "Graph home" navigator + Review
//    queue (COR-10 §3-4). Mirrors custom-backend/knowledge-graph's own app/schemas.py shapes. ──

export interface Project {
  project_id: string;
  name: string;
}

export type FactState = "linked" | "review" | "unlinked";

export interface Fact {
  fact_id: string;
  subject_text: string;
  relationship: string;
  object_text: string;
  source_document_id: string;
  confidence_score: number;
  state: FactState;
  linked_entity_type: "project" | "meeting" | "person" | null;
  linked_entity_id: string | null;
  created_at: string;
  // The exact filename knowledge-base's own GET /documents returns for source_document_id —
  // identical to what Sources displays, resolved server-side (kb_client.fetch_filenames), never
  // re-derived here. Null if the source document is gone or knowledge-base was unreachable.
  source_filename: string | null;
}

export interface ReviewFact extends Fact {
  guessed_match_name: string | null;
}

export interface GraphHome {
  people: PersonSummary[];
  meetings: MeetingSummary[];
  projects: Project[];
  facts: Fact[];
}

export interface PersonGraph {
  person: Person;
  meetings: Meeting[];
  co_attendees: Person[];
  decisions: Decision[];
  action_items: ActionItem[];
}

export interface MeetingGraph {
  meeting: Meeting;
  project: Project | null;
  attendees: Person[];
  decisions: Decision[];
  action_items: ActionItem[];
}

export interface ProjectGraph {
  project: Project;
  meetings: Meeting[];
  decisions: Decision[];
  action_items: ActionItem[];
  linked_facts: Fact[];
}

export async function graphHome(): Promise<GraphHome> {
  return getJson<GraphHome>("/api/knowledge-graph/graph", { cache: "no-store" });
}

export async function graphPerson(personId: string): Promise<PersonGraph> {
  return getJson<PersonGraph>(`/api/knowledge-graph/graph/person/${encodeURIComponent(personId)}`, { cache: "no-store" });
}

export async function graphMeeting(meetingId: string): Promise<MeetingGraph> {
  return getJson<MeetingGraph>(`/api/knowledge-graph/graph/meeting/${encodeURIComponent(meetingId)}`, { cache: "no-store" });
}

export async function graphProject(projectId: string): Promise<ProjectGraph> {
  return getJson<ProjectGraph>(`/api/knowledge-graph/graph/project/${encodeURIComponent(projectId)}`, { cache: "no-store" });
}

export async function factsReview(): Promise<ReviewFact[]> {
  return getJson<ReviewFact[]>("/api/knowledge-graph/graph/facts/review", { cache: "no-store" });
}

export async function resolveFact(factId: string, confirm: boolean): Promise<Fact> {
  return getJson<Fact>(`/api/knowledge-graph/graph/facts/${encodeURIComponent(factId)}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm }),
  });
}
