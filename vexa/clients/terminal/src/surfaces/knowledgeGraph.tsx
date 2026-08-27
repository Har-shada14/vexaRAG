"use client";
/** Graph — the hybrid knowledge graph's click-through browser (COR-10 §4): structured entities
 *  (person/meeting/project/decision/action-item) PLUS generic facts extracted from documents,
 *  unified in one breadcrumb-navigable view, matching the approved kg-full-model mockup: a
 *  "Graph home" showing a compact preview of each section (people/meetings/projects/facts) with
 *  a "see all" entry point into a searchable, paginated (12/page) list for that section; facts'
 *  list additionally has state filter buttons (all/linked/review/unlinked). Per the approved
 *  design, the person detail view intentionally shows ONLY "Attended" and "Assigned action
 *  items" — no "Has met with" (co-attendees) or "Decisions" section.
 *
 *  Nested INSIDE "Knowledge" — its left-rail nav entry (`GraphNav`, exported below) is rendered
 *  by workspace.tsx's own Knowledge panel, not registered as its own top-level `registerList`
 *  item. The center-panel tab itself (`registerTab("knowledgeGraph", ...)`) is unchanged.
 *
 *  Data flow: `GET /graph` ("Graph home") is fetched ONCE per panel mount and doubles as a
 *  lookup cache (id -> name) for chip labels AND as the data source for every "All X" list view
 *  below — it already returns every known person/meeting/project/fact unconditionally, so list
 *  search/pagination/filtering is done client-side over that same cache rather than adding new
 *  backend list endpoints (there are none in the brief). Person/meeting/project DETAIL views
 *  fetch their own `/graph/{type}/{id}` for the relationship data. Decision/action-item/fact have
 *  no detail endpoint of their own (not in the brief's endpoint list) — their view renders
 *  straight from the object already in hand from whichever parent view surfaced it, resolving any
 *  meeting/project/entity NAME through the same home cache.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { type TabDescriptor } from "../workbench/layout";
import { registerTab } from "../contributions";
import { Icon } from "../ui-kit";
import { usePreviewPinTab } from "./previewPinTab";
import { presentError } from "./apiClient";
import {
  factsReview, graphHome, graphMeeting, graphPerson, graphProject, resolveFact,
  type ActionItem, type Decision, type Fact, type FactState, type GraphHome, type Meeting,
  type MeetingGraph, type MeetingSummary, type Person, type PersonGraph, type PersonSummary,
  type Project, type ProjectGraph, type ReviewFact,
} from "./knowledgeGraphApi";

export const GRAPH_BOARD: TabDescriptor = { id: "board:knowledgeGraph", title: "Graph", kind: "knowledgeGraph", params: {}, context: null };

// ── nav entry point — rendered inside Knowledge's own panel (workspace.tsx), not a top-level
//    rail item of its own. Exported for that reuse. ──────────────────────────────────────────
export function GraphNav() {
  const nav = usePreviewPinTab<HTMLButtonElement>(GRAPH_BOARD);
  return (
    <button onClick={nav.onClick} onDoubleClick={nav.onDoubleClick} style={{ display: "flex", alignItems: "center", gap: 8, width: "100%", padding: "8px 9px", borderRadius: 7, border: "1px solid var(--line2)", background: "var(--panel)", color: "var(--t1)", fontSize: 13, cursor: "pointer" }}>
      <Icon name="link" size={14} />Graph
    </button>
  );
}

function fmtDate(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function Empty({ children }: { children: React.ReactNode }) {
  return <span style={{ fontSize: 11.5, color: "var(--t3)", fontStyle: "italic" }}>{children}</span>;
}

function ErrorNote({ message }: { message: string }) {
  return <div role="alert" style={{ fontSize: 12, color: "var(--danger)", padding: "8px 2px" }}>⚠ {message}</div>;
}

function Loading() {
  return <div style={{ fontSize: 12, color: "var(--t3)" }}>Loading…</div>;
}

// ── entity type visuals — matches the approved mockup's own legend exactly (color + emoji per
//    entity type; state badges reuse the app's existing --green/--danger tokens rather than the
//    mockup's own hex, per "green=linked, red=unlinked/review" in the brief). ──────────────────
type EntityKind = "person" | "meeting" | "project" | "decision" | "action" | "fact";

const TYPE_META: Record<EntityKind, { icon: string; color: string; bg: string; label: string }> = {
  person: { icon: "👤", color: "var(--blue)", bg: "var(--bluebg)", label: "person" },
  meeting: { icon: "📅", color: "var(--warn)", bg: "var(--warnbg)", label: "meeting" },
  project: { icon: "🏷", color: "var(--violet)", bg: "var(--violetbg)", label: "project" },
  decision: { icon: "✓", color: "var(--green)", bg: "var(--greenbg)", label: "decision" },
  action: { icon: "☐", color: "var(--danger)", bg: "var(--dangerbg)", label: "action" },
  fact: { icon: "🔗", color: "var(--pink)", bg: "var(--pinkbg)", label: "fact" },
};

function TypeTag({ kind }: { kind: EntityKind }) {
  const m = TYPE_META[kind];
  return (
    <span style={{ fontSize: 9, padding: "1px 7px", borderRadius: 999, fontFamily: "var(--mono)", background: m.bg, color: m.color, flex: "none" }}>
      {m.label}
    </span>
  );
}

function StructuredBadge() {
  return (
    <span style={{ fontSize: 9.5, padding: "2px 9px", borderRadius: 999, fontFamily: "var(--mono)", background: "var(--warnbg)", color: "var(--warn)" }}>
      structured
    </span>
  );
}

function FactStateBadge({ fact }: { fact: Fact }) {
  const linked = fact.state === "linked";
  const label = `${fact.state} · ${Math.round(fact.confidence_score * 100)}%`;
  return (
    <span style={{ fontSize: 9.5, padding: "2px 9px", borderRadius: 999, fontFamily: "var(--mono)", color: linked ? "var(--green)" : "var(--danger)", background: linked ? "var(--greenbg)" : "var(--dangerbg)" }}>
      {label}
    </span>
  );
}

// ── clickable chip — one node in the graph, any type ────────────────────────────────────
function NodeChip({ kind, icon, label, extra, onClick }: { kind: EntityKind; icon?: string; label: string; extra?: React.ReactNode; onClick: () => void }) {
  const shown = label.length > 46 ? `${label.slice(0, 45)}…` : label;
  return (
    <button onClick={onClick} title={label} style={{
      display: "inline-flex", alignItems: "center", gap: 7, padding: "7px 12px", borderRadius: 8,
      border: "1px solid var(--line)", background: "var(--panel)", cursor: "pointer", fontSize: 12,
      color: "var(--t1)",
    }}>
      <span>{icon ?? TYPE_META[kind].icon}</span>
      <span>{shown}</span>
      <TypeTag kind={kind} />
      {extra}
    </button>
  );
}

function ChipRow({ children, empty }: { children: React.ReactNode; empty?: boolean }) {
  if (empty) return <Empty>{children}</Empty>;
  return <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>{children}</div>;
}

// ── "see all" entry point — always rendered on Graph home regardless of overflow, so the
//    search/pagination pattern below is provable even at today's small record counts. ──────────
function SeeAllChip({ count, onClick }: { count: number; onClick: () => void }) {
  return (
    <button onClick={onClick} style={{
      display: "inline-flex", alignItems: "center", gap: 7, padding: "7px 13px", borderRadius: 8,
      border: "1px dashed var(--line2)", background: "transparent", color: "var(--accent)",
      cursor: "pointer", fontSize: 12,
    }}>
      {`See all ${count} →`}
    </button>
  );
}

// ── search box — no shared primitive exists anywhere in this codebase (every list surface
//    builds one inline); kept local here rather than promoted to ui-kit to stay inside the Graph
//    sub-tab's own files. No debounce, matching this app's existing search-input convention
//    (admin.tsx, workspace.tsx's file finder) — filtering runs over an already-loaded in-memory
//    array, so there's nothing expensive to debounce against. ───────────────────────────────────
function SearchInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <div style={{ position: "relative", maxWidth: 320, marginBottom: 14 }}>
      <Icon name="search" size={12} style={{ position: "absolute", left: 11, top: 9, color: "var(--t3)", pointerEvents: "none" }} />
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        spellCheck={false}
        style={{
          width: "100%", boxSizing: "border-box", fontSize: 12.5, padding: "7px 10px 7px 28px",
          background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 8,
          color: "var(--t1)", outline: "none",
        }}
      />
    </div>
  );
}

const PAGE_SIZE = 12;

// ── pagination — likewise no shared primitive exists in this codebase (confirmed: no
//    page-size/current-page/"Showing X to Y of Z" convention anywhere else); this is the first
//    real pagination UI in the app, kept local to the Graph sub-tab for the same reason as
//    SearchInput above. ─────────────────────────────────────────────────────────────────────────
function Pagination({ page, total, onPage }: { page: number; total: number; onPage: (p: number) => void }) {
  if (total === 0) return null;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const from = (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, total);
  return (
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 14, fontSize: 11.5, color: "var(--t3)", flexWrap: "wrap", gap: 10 }}>
      <div>Showing {from} to {to} of {total}</div>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
          <button key={p} onClick={() => onPage(p)} style={{
            padding: "5px 11px", borderRadius: 6, cursor: "pointer", fontSize: 11.5,
            border: `1px solid ${p === page ? "var(--warn)" : "var(--line)"}`,
            background: p === page ? "var(--warnbg)" : "var(--panel)",
            color: p === page ? "var(--warn)" : "var(--t2)",
            fontWeight: p === page ? 600 : 400,
          }}>
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}

function Section({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 20 }}>
      <div style={{ fontSize: 10.5, color: "var(--accent)", textTransform: "uppercase", letterSpacing: ".07em", fontWeight: 600, marginBottom: 8 }}>{label}</div>
      {children}
    </div>
  );
}

function EntityHeader({ icon, title, badge, sub }: { icon: string; title: string; badge?: React.ReactNode; sub?: string }) {
  return (
    <div style={{ marginBottom: sub ? 4 : 18 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: sub ? 4 : 0 }}>
        <span style={{ fontSize: 19 }}>{icon}</span>
        <span style={{ fontSize: 17, fontWeight: 600, color: "var(--t1)" }}>{title}</span>
        {badge}
      </div>
      {sub && <div style={{ fontSize: 11.5, color: "var(--t3)", marginBottom: 18 }}>{sub}</div>}
    </div>
  );
}

// ── navigation model — a breadcrumb stack. person/meeting/project/review are fetchable by id;
//    decision/action/fact have no detail endpoint of their own, so their crumb carries the whole
//    object already in hand (see file header). "list" is client-only (search+pagination over the
//    home cache, see file header) — no fetch of its own either. ──────────────────────────────
export type ListType = "people" | "meetings" | "projects" | "facts";

const LIST_LABELS: Record<ListType, string> = { people: "People", meetings: "Meetings", projects: "Projects", facts: "Facts" };

type Crumb =
  | { kind: "person"; id: string }
  | { kind: "meeting"; id: string }
  | { kind: "project"; id: string }
  | { kind: "review" }
  | { kind: "list"; listType: ListType }
  | { kind: "decision"; data: Decision }
  | { kind: "action"; data: ActionItem }
  | { kind: "fact"; data: Fact };

function crumbLabel(c: Crumb, home: GraphHome | null): string {
  switch (c.kind) {
    case "person": return home?.people.find((p) => p.person_id === c.id)?.name || home?.people.find((p) => p.person_id === c.id)?.email || c.id;
    case "meeting": return home?.meetings.find((m) => m.meeting_id === c.id)?.title || c.id;
    case "project": return home?.projects.find((p) => p.project_id === c.id)?.name || c.id;
    case "review": return "Review queue";
    case "list": return `All ${LIST_LABELS[c.listType]}`;
    case "decision": return c.data.text;
    case "action": return c.data.text;
    case "fact": return `${c.data.subject_text} → ${c.data.relationship} → ${c.data.object_text}`;
  }
}

function Breadcrumb({ history, home, onHome, onJump }: { history: Crumb[]; home: GraphHome | null; onHome: () => void; onJump: (i: number) => void }) {
  return (
    <div style={{ padding: "11px 4px", borderBottom: "1px solid var(--line)", fontSize: 11.5, color: "var(--t3)", display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap", marginBottom: 16 }}>
      <span onClick={onHome} style={{ color: "var(--accent)", cursor: "pointer" }}>Graph home</span>
      {history.map((c, i) => {
        const label = crumbLabel(c, home);
        const shown = label.length > 40 ? `${label.slice(0, 39)}…` : label;
        return (
          <span key={i} style={{ display: "flex", gap: 6, alignItems: "center" }}>
            <span style={{ color: "var(--line2)" }}>›</span>
            <span onClick={() => onJump(i)} style={{ color: "var(--accent)", cursor: "pointer" }} title={label}>{shown}</span>
          </span>
        );
      })}
    </div>
  );
}

// ── "Graph home" — compact previews only (per the approved design: nothing renders every
//    record at once); each section always offers a "see all" entry into its own searchable,
//    paginated list, regardless of whether it currently has more than PREVIEW_COUNT items, so the
//    pattern is provably correct before any section grows large. ─────────────────────────────
const PREVIEW_COUNT = 4;

function GraphHomeView({ home, onNavigate }: { home: GraphHome; onNavigate: (c: Crumb) => void }) {
  return (
    <div>
      <EntityHeader icon="🌐" title="Whole Graph — hybrid model"
        sub="Structured tables (people, meetings, projects, decisions, actions) + one generic fact table for anything else, unified in one clickable graph. Nothing renders every record at once — each section below shows a few, with a link to the full searchable/paginated list." />

      <Section label={`🗂 People (${home.people.length} total)`}>
        <ChipRow empty={home.people.length === 0}>
          {home.people.length === 0
            ? "No people yet — attendee data comes from the calendar invite at sync time; none of the meetings ingested so far have carried one (a calendar-synced meeting whose feed omits attendees looks the same as an uninvited join)."
            : <>
                {home.people.slice(0, PREVIEW_COUNT).map((p) => (
                  <NodeChip key={p.person_id} kind="person" label={p.name || p.email || p.person_id} onClick={() => onNavigate({ kind: "person", id: p.person_id })} />
                ))}
                <SeeAllChip count={home.people.length} onClick={() => onNavigate({ kind: "list", listType: "people" })} />
              </>}
        </ChipRow>
      </Section>

      <Section label={`🗂 Meetings (${home.meetings.length} total)`}>
        <ChipRow empty={home.meetings.length === 0}>
          {home.meetings.length === 0
            ? "No meetings ingested yet — this fills in automatically once notes-generation has summarized one."
            : <>
                {home.meetings.slice(0, PREVIEW_COUNT).map((m) => (
                  <NodeChip key={m.meeting_id} kind="meeting" label={m.title || m.meeting_id} onClick={() => onNavigate({ kind: "meeting", id: m.meeting_id })} />
                ))}
                <SeeAllChip count={home.meetings.length} onClick={() => onNavigate({ kind: "list", listType: "meetings" })} />
              </>}
        </ChipRow>
      </Section>

      <Section label={`🗂 Projects (${home.projects.length} total)`}>
        <ChipRow empty={home.projects.length === 0}>
          {home.projects.length === 0
            ? "No projects yet — nothing upstream tags a meeting/decision/action item with a project."
            : <>
                {home.projects.slice(0, PREVIEW_COUNT).map((p) => (
                  <NodeChip key={p.project_id} kind="project" label={p.name} onClick={() => onNavigate({ kind: "project", id: p.project_id })} />
                ))}
                <SeeAllChip count={home.projects.length} onClick={() => onNavigate({ kind: "list", listType: "projects" })} />
              </>}
        </ChipRow>
      </Section>

      <div style={{ background: "var(--panel)", border: "1px dashed var(--line2)", borderRadius: 8, padding: "11px 15px", fontSize: 11, color: "var(--t3)", margin: "6px 0 18px" }}>
        Below: raw facts extracted from documents — each shows its real confidence score and resolution state. Use <b style={{ color: "var(--t1)" }}>Review queue</b> above, or the review filter in <b style={{ color: "var(--t1)" }}>All Facts</b>, to resolve pending ones.
      </div>

      <Section label={`🔗 Generic facts — from documents (${home.facts.length} total)`}>
        <ChipRow empty={home.facts.length === 0}>
          {home.facts.length === 0
            ? "No facts extracted yet — this fills in automatically once a document finishes uploading and processing."
            : <>
                {home.facts.slice(0, PREVIEW_COUNT).map((f) => (
                  <NodeChip key={f.fact_id} kind="fact" label={`${f.subject_text} → ${f.relationship} → ${f.object_text}`}
                    extra={<FactStateBadge fact={f} />} onClick={() => onNavigate({ kind: "fact", data: f })} />
                ))}
                <SeeAllChip count={home.facts.length} onClick={() => onNavigate({ kind: "list", listType: "facts" })} />
              </>}
        </ChipRow>
      </Section>
    </div>
  );
}

// ── "All X" — one searchable, paginated (12/page) list view for each section, built entirely
//    client-side over the `home` object already fetched once for the whole panel (see file
//    header) — the brief's own endpoint list has no dedicated list endpoints, so there is no
//    backend call to make here. Facts additionally get state filter buttons (all/linked/
//    review/unlinked) that reset to page 1, since that list grows fastest (multiple facts per
//    uploaded document) and users often want just the review queue without paging through
//    already-resolved facts. ─────────────────────────────────────────────────────────────────
type FactFilter = "all" | FactState;

const tdStyle: React.CSSProperties = { padding: "9px 10px", fontSize: 12.5, borderBottom: "1px solid var(--line)" };
const thStyle: React.CSSProperties = { textAlign: "left", fontSize: 10, textTransform: "uppercase", letterSpacing: ".06em", color: "var(--t3)", padding: "8px 10px", borderBottom: "1px solid var(--line)" };
const cardGridStyle: React.CSSProperties = { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: 9, marginBottom: 6 };
const cardStyle: React.CSSProperties = { textAlign: "left", background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 9, padding: 11, cursor: "pointer" };

function ListView({ listType, home, onNavigate }: { listType: ListType; home: GraphHome; onNavigate: (c: Crumb) => void }) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [factFilter, setFactFilter] = useState<FactFilter>("all");

  const projectNameById = useMemo(() => {
    const map = new Map<string, string>();
    home.projects.forEach((p) => map.set(p.project_id, p.name));
    return map;
  }, [home.projects]);

  const handleQueryChange = useCallback((v: string) => { setQuery(v); setPage(1); }, []);
  const handleFactFilter = useCallback((f: FactFilter) => { setFactFilter(f); setPage(1); }, []);

  const q = query.trim().toLowerCase();

  const filteredPeople = useMemo(() => home.people.filter((p) =>
    !q || (p.name || "").toLowerCase().includes(q) || (p.email || "").toLowerCase().includes(q)), [home.people, q]);
  const filteredMeetings = useMemo(() => home.meetings.filter((m) => {
    if (!q) return true;
    const projectName = m.project_id ? projectNameById.get(m.project_id) || "" : "";
    return (m.title || "").toLowerCase().includes(q) || (m.platform || "").toLowerCase().includes(q) || projectName.toLowerCase().includes(q);
  }), [home.meetings, q, projectNameById]);
  const filteredProjects = useMemo(() => home.projects.filter((p) => !q || p.name.toLowerCase().includes(q)), [home.projects, q]);
  const filteredFacts = useMemo(() => home.facts
    .filter((f) => factFilter === "all" || f.state === factFilter)
    .filter((f) => !q || f.subject_text.toLowerCase().includes(q) || f.relationship.toLowerCase().includes(q) || f.object_text.toLowerCase().includes(q)),
    [home.facts, q, factFilter]);

  const total = listType === "people" ? filteredPeople.length : listType === "meetings" ? filteredMeetings.length
    : listType === "projects" ? filteredProjects.length : filteredFacts.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const from = (safePage - 1) * PAGE_SIZE;

  const totalUnfiltered = listType === "people" ? home.people.length : listType === "meetings" ? home.meetings.length
    : listType === "projects" ? home.projects.length : home.facts.length;

  return (
    <div>
      <EntityHeader icon="📋" title={`All ${LIST_LABELS[listType]}`}
        sub={`${totalUnfiltered} total. Searchable and paginated (${PAGE_SIZE} per page) — nothing renders all at once.`} />

      <SearchInput value={query} onChange={handleQueryChange} placeholder={`Search ${LIST_LABELS[listType].toLowerCase()}…`} />

      {listType === "facts" && (
        <div style={{ display: "flex", gap: 6, marginBottom: 14 }}>
          {(["all", "linked", "review", "unlinked"] as FactFilter[]).map((f) => (
            <button key={f} onClick={() => handleFactFilter(f)} style={{
              padding: "5px 12px", borderRadius: 999, cursor: "pointer", fontSize: 11.5, textTransform: "capitalize",
              border: `1px solid ${factFilter === f ? "var(--warn)" : "var(--line)"}`,
              background: factFilter === f ? "var(--warnbg)" : "var(--panel)",
              color: factFilter === f ? "var(--warn)" : "var(--t2)",
              fontWeight: factFilter === f ? 600 : 400,
            }}>
              {f}
            </button>
          ))}
        </div>
      )}

      {total === 0 ? (
        <Empty>No {LIST_LABELS[listType].toLowerCase()} match{q ? ` "${query}"` : " these filters"}.</Empty>
      ) : listType === "people" ? (
        <div style={cardGridStyle}>
          {filteredPeople.slice(from, from + PAGE_SIZE).map((p) => (
            <button key={p.person_id} onClick={() => onNavigate({ kind: "person", id: p.person_id })} style={cardStyle}>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--t1)", marginBottom: 3 }}>{p.name || p.email}</div>
              <div style={{ fontSize: 10, color: "var(--t3)" }}>{p.meeting_count} meeting{p.meeting_count === 1 ? "" : "s"}, {p.action_item_count} task{p.action_item_count === 1 ? "" : "s"}</div>
            </button>
          ))}
        </div>
      ) : listType === "meetings" ? (
        <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: 4 }}>
          <thead><tr>{["Meeting", "Date", "Attendees", "Project"].map((h) => <th key={h} style={thStyle}>{h}</th>)}</tr></thead>
          <tbody>
            {filteredMeetings.slice(from, from + PAGE_SIZE).map((m) => (
              <tr key={m.meeting_id} onClick={() => onNavigate({ kind: "meeting", id: m.meeting_id })} style={{ cursor: "pointer" }}>
                <td style={tdStyle}>{m.title || m.meeting_id}</td>
                <td style={tdStyle}>{fmtDate(m.date) || "—"}</td>
                <td style={tdStyle}>{m.attendee_count}</td>
                <td style={tdStyle}>{m.project_id ? (projectNameById.get(m.project_id) || m.project_id) : <Empty>Not tagged</Empty>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : listType === "projects" ? (
        <div style={cardGridStyle}>
          {filteredProjects.slice(from, from + PAGE_SIZE).map((p) => (
            <button key={p.project_id} onClick={() => onNavigate({ kind: "project", id: p.project_id })} style={cardStyle}>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--t1)" }}>{p.name}</div>
            </button>
          ))}
        </div>
      ) : (
        <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: 4 }}>
          <thead><tr>{["Fact", "Source", "State", "Confidence"].map((h) => <th key={h} style={thStyle}>{h}</th>)}</tr></thead>
          <tbody>
            {filteredFacts.slice(from, from + PAGE_SIZE).map((f) => (
              <tr key={f.fact_id} onClick={() => onNavigate({ kind: "fact", data: f })} style={{ cursor: "pointer" }}>
                <td style={tdStyle}>{`${f.subject_text} → ${f.relationship} → ${f.object_text}`}</td>
                <td style={tdStyle}>{f.source_filename ?? <Empty>unknown</Empty>}</td>
                <td style={tdStyle}><FactStateBadge fact={f} /></td>
                <td style={tdStyle}>{Math.round(f.confidence_score * 100)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <Pagination page={safePage} total={total} onPage={setPage} />
    </div>
  );
}

// ── person view ──────────────────────────────────────────────────────────────────────────
function PersonView({ personId, onNavigate }: { personId: string; onNavigate: (c: Crumb) => void }) {
  const [data, setData] = useState<PersonGraph | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    (async () => {
      try {
        const d = await graphPerson(personId);
        if (!cancelled) setData(d);
      } catch (e: unknown) {
        if (!cancelled) setError(presentError(e).headline);
      }
    })();
    return () => { cancelled = true; };
  }, [personId]);

  if (error) return <ErrorNote message={error} />;
  if (!data) return <Loading />;

  return (
    <div>
      <EntityHeader icon="👤" title={data.person.name || data.person.email || data.person.person_id} badge={<StructuredBadge />}
        sub="Every connection this person has, across the whole graph." />

      <Section label="Attended">
        <ChipRow empty={data.meetings.length === 0}>
          {data.meetings.length === 0 ? "No meetings attended yet." : data.meetings.map((m) => (
            <NodeChip key={m.meeting_id} kind="meeting" label={m.title || m.meeting_id} onClick={() => onNavigate({ kind: "meeting", id: m.meeting_id })} />
          ))}
        </ChipRow>
      </Section>

      <Section label="Assigned action items">
        <ChipRow empty={data.action_items.length === 0}>
          {data.action_items.length === 0 ? "None." : data.action_items.map((a) => (
            <NodeChip key={a.item_id} kind="action" label={a.text} onClick={() => onNavigate({ kind: "action", data: a })} />
          ))}
        </ChipRow>
      </Section>
    </div>
  );
}

const MEETING_ATTENDEE_CAP = 10;

// ── meeting view ─────────────────────────────────────────────────────────────────────────
function MeetingView({ meetingId, home, onNavigate }: { meetingId: string; home: GraphHome | null; onNavigate: (c: Crumb) => void }) {
  const [data, setData] = useState<MeetingGraph | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    (async () => {
      try {
        const d = await graphMeeting(meetingId);
        if (!cancelled) setData(d);
      } catch (e: unknown) {
        if (!cancelled) setError(presentError(e).headline);
      }
    })();
    return () => { cancelled = true; };
  }, [meetingId]);

  const meetingFacts = useMemo(
    () => (home?.facts ?? []).filter((f) => f.state === "linked" && f.linked_entity_type === "meeting" && f.linked_entity_id === meetingId),
    [home, meetingId],
  );

  if (error) return <ErrorNote message={error} />;
  if (!data) return <Loading />;

  return (
    <div>
      <EntityHeader icon="📅" title={data.meeting.title || data.meeting.meeting_id} badge={<StructuredBadge />}
        sub={[fmtDate(data.meeting.date), data.meeting.platform].filter(Boolean).join(" · ") || undefined} />

      <Section label="Belongs to project">
        <ChipRow empty={!data.project}>
          {data.project
            ? <NodeChip kind="project" label={data.project.name} onClick={() => onNavigate({ kind: "project", id: data.project!.project_id })} />
            : "Not tagged — project tagging isn't wired up anywhere upstream yet."}
        </ChipRow>
      </Section>

      <Section label={`Attendees (${data.attendees.length})`}>
        <ChipRow empty={data.attendees.length === 0}>
          {data.attendees.length === 0
            ? "No attendee data for this meeting — either it wasn't joined via a calendar invite, or the calendar feed didn't include an attendee list for this event."
            : <>
                {data.attendees.slice(0, MEETING_ATTENDEE_CAP).map((p) => (
                  <NodeChip key={p.person_id} kind="person" label={p.name || p.email || p.person_id} onClick={() => onNavigate({ kind: "person", id: p.person_id })} />
                ))}
                {data.attendees.length > MEETING_ATTENDEE_CAP && (
                  <span style={{ fontSize: 11.5, color: "var(--t3)", fontStyle: "italic" }}>+{data.attendees.length - MEETING_ATTENDEE_CAP} more attendees</span>
                )}
              </>}
        </ChipRow>
      </Section>

      <Section label="Decisions">
        <ChipRow empty={data.decisions.length === 0}>
          {data.decisions.length === 0 ? "No decisions extracted from this meeting." : data.decisions.map((d) => (
            <NodeChip key={d.decision_id} kind="decision" label={d.text} onClick={() => onNavigate({ kind: "decision", data: d })} />
          ))}
        </ChipRow>
      </Section>

      <Section label="Action items">
        <ChipRow empty={data.action_items.length === 0}>
          {data.action_items.length === 0 ? "No action items extracted from this meeting." : data.action_items.map((a) => (
            <NodeChip key={a.item_id} kind="action" label={a.text} onClick={() => onNavigate({ kind: "action", data: a })} />
          ))}
        </ChipRow>
      </Section>

      <Section label="Generic facts mentioning this meeting">
        <ChipRow empty={meetingFacts.length === 0}>
          {meetingFacts.length === 0
            ? "None yet — same rule as projects: only confidently-linked facts (not pending-review guesses) appear here."
            : meetingFacts.map((f) => (
              <NodeChip key={f.fact_id} kind="fact" label={`${f.subject_text} → ${f.relationship} → ${f.object_text}`}
                extra={<FactStateBadge fact={f} />} onClick={() => onNavigate({ kind: "fact", data: f })} />
            ))}
        </ChipRow>
      </Section>
    </div>
  );
}

// ── project view ─────────────────────────────────────────────────────────────────────────
function ProjectView({ projectId, onNavigate }: { projectId: string; onNavigate: (c: Crumb) => void }) {
  const [data, setData] = useState<ProjectGraph | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    (async () => {
      try {
        const d = await graphProject(projectId);
        if (!cancelled) setData(d);
      } catch (e: unknown) {
        if (!cancelled) setError(presentError(e).headline);
      }
    })();
    return () => { cancelled = true; };
  }, [projectId]);

  if (error) return <ErrorNote message={error} />;
  if (!data) return <Loading />;

  return (
    <div>
      <EntityHeader icon="🏷" title={data.project.name} badge={<StructuredBadge />}
        sub="Structured meeting data, PLUS any confidently-linked generic facts. Medium/low-confidence facts do NOT appear here." />

      <Section label="🗂 Meetings">
        <ChipRow empty={data.meetings.length === 0}>
          {data.meetings.length === 0 ? "None." : data.meetings.map((m) => (
            <NodeChip key={m.meeting_id} kind="meeting" label={m.title || m.meeting_id} onClick={() => onNavigate({ kind: "meeting", id: m.meeting_id })} />
          ))}
        </ChipRow>
      </Section>

      <Section label="🗂 Decisions">
        <ChipRow empty={data.decisions.length === 0}>
          {data.decisions.length === 0 ? "None." : data.decisions.map((d) => (
            <NodeChip key={d.decision_id} kind="decision" label={d.text} onClick={() => onNavigate({ kind: "decision", data: d })} />
          ))}
        </ChipRow>
      </Section>

      <Section label="🗂 Action items">
        <ChipRow empty={data.action_items.length === 0}>
          {data.action_items.length === 0 ? "None." : data.action_items.map((a) => (
            <NodeChip key={a.item_id} kind="action" label={a.text} onClick={() => onNavigate({ kind: "action", data: a })} />
          ))}
        </ChipRow>
      </Section>

      <Section label="🔗 Linked generic facts — from documents">
        <ChipRow empty={data.linked_facts.length === 0}>
          {data.linked_facts.length === 0 ? "None linked yet." : data.linked_facts.map((f) => (
            <NodeChip key={f.fact_id} kind="fact" label={`${f.subject_text} → ${f.relationship} → ${f.object_text}`}
              extra={<FactStateBadge fact={f} />} onClick={() => onNavigate({ kind: "fact", data: f })} />
          ))}
        </ChipRow>
      </Section>
    </div>
  );
}

// ── decision / action-item views — client-only, no detail endpoint of their own (see file
//    header); render straight from the object already in hand, resolving meeting/project NAMES
//    through the home cache. ─────────────────────────────────────────────────────────────────
function DecisionView({ decision, home, onNavigate }: { decision: Decision; home: GraphHome | null; onNavigate: (c: Crumb) => void }) {
  const meeting = home?.meetings.find((m) => m.meeting_id === decision.meeting_id);
  const project = home?.projects.find((p) => p.project_id === decision.project_id);
  return (
    <div>
      <EntityHeader icon="✓" title={decision.text} badge={<StructuredBadge />} />
      <Section label="From meeting">
        <ChipRow empty={!decision.meeting_id}>
          {decision.meeting_id
            ? <NodeChip kind="meeting" label={meeting?.title || decision.meeting_id} onClick={() => onNavigate({ kind: "meeting", id: decision.meeting_id! })} />
            : "No meeting reference."}
        </ChipRow>
      </Section>
      <Section label="Project">
        <ChipRow empty={!decision.project_id}>
          {decision.project_id
            ? <NodeChip kind="project" label={project?.name || decision.project_id} onClick={() => onNavigate({ kind: "project", id: decision.project_id! })} />
            : "Not tagged."}
        </ChipRow>
      </Section>
    </div>
  );
}

function ActionView({ action, home, onNavigate }: { action: ActionItem; home: GraphHome | null; onNavigate: (c: Crumb) => void }) {
  const meeting = home?.meetings.find((m) => m.meeting_id === action.meeting_id);
  const project = home?.projects.find((p) => p.project_id === action.project_id);
  const assignee = home?.people.find((p) => p.person_id === action.assigned_person_id);
  return (
    <div>
      <EntityHeader icon="☐" title={action.text} badge={<StructuredBadge />} />
      <Section label="From meeting">
        <ChipRow empty={!action.meeting_id}>
          {action.meeting_id
            ? <NodeChip kind="meeting" label={meeting?.title || action.meeting_id} onClick={() => onNavigate({ kind: "meeting", id: action.meeting_id! })} />
            : "No meeting reference."}
        </ChipRow>
      </Section>
      <Section label="Project">
        <ChipRow empty={!action.project_id}>
          {action.project_id
            ? <NodeChip kind="project" label={project?.name || action.project_id} onClick={() => onNavigate({ kind: "project", id: action.project_id! })} />
            : "Not tagged."}
        </ChipRow>
      </Section>
      <Section label="Assigned to">
        <ChipRow empty={!action.assigned_person_id}>
          {action.assigned_person_id
            ? <NodeChip kind="person" label={assignee?.name || assignee?.email || action.assigned_person_id} onClick={() => onNavigate({ kind: "person", id: action.assigned_person_id! })} />
            : "Unassigned."}
        </ChipRow>
      </Section>
    </div>
  );
}

// ── fact view — client-only (see file header); "Linked to" resolves through the home cache. ──
function FactView({ fact: initialFact, home, onNavigate, onResolvedAny }: { fact: Fact; home: GraphHome | null; onNavigate: (c: Crumb) => void; onResolvedAny: () => void }) {
  // Local copy so a resolve action updates this view immediately — the crumb itself carries the
  // object as it was at click-time (see file header on decision/action/fact crumbs), and
  // `onResolvedAny` separately refreshes the shared home cache so every OTHER view (project's
  // linked facts, the All Facts list, etc.) picks up the change too.
  const [fact, setFact] = useState(initialFact);
  useEffect(() => { setFact(initialFact); }, [initialFact]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resolve = useCallback(async (confirm: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await resolveFact(fact.fact_id, confirm);
      setFact(updated);
      onResolvedAny();
    } catch (e: unknown) {
      setError(presentError(e).headline);
    } finally {
      setBusy(false);
    }
  }, [fact.fact_id, onResolvedAny]);

  const stateLabel = fact.state === "linked" ? "AUTO-LINKED" : fact.state === "review" ? "PENDING REVIEW" : "UNLINKED";
  const linkedName = fact.linked_entity_type === "project" ? home?.projects.find((p) => p.project_id === fact.linked_entity_id)?.name
    : fact.linked_entity_type === "meeting" ? home?.meetings.find((m) => m.meeting_id === fact.linked_entity_id)?.title
    : fact.linked_entity_type === "person" ? (home?.people.find((p) => p.person_id === fact.linked_entity_id)?.name || home?.people.find((p) => p.person_id === fact.linked_entity_id)?.email)
    : undefined;

  return (
    <div>
      <EntityHeader icon="🔗" title="Generic Fact"
        badge={
          <span style={{ fontSize: 9.5, padding: "2px 9px", borderRadius: 999, fontFamily: "var(--mono)", color: fact.state === "linked" ? "var(--green)" : "var(--danger)", background: fact.state === "linked" ? "var(--greenbg)" : "var(--dangerbg)" }}>
            {stateLabel} · {Math.round(fact.confidence_score * 100)}%
          </span>
        }
        sub={`Extracted from ${fact.source_filename ? `"${fact.source_filename}"` : `document ${fact.source_document_id}`} — did not fit any structured table, stored as a raw triple instead. Same filename Sources shows for this document.`} />

      <Section label="Subject"><div style={{ fontSize: 13, color: "var(--t1)" }}>{fact.subject_text}</div></Section>
      <Section label="Relationship"><div style={{ fontSize: 13, color: "var(--t2)", fontFamily: "var(--mono)" }}>{fact.relationship}</div></Section>
      <Section label="Object"><div style={{ fontSize: 13, color: "var(--t1)" }}>{fact.object_text}</div></Section>

      {fact.state === "linked" && fact.linked_entity_type && fact.linked_entity_id && (
        <Section label="Linked to (structured)">
          <ChipRow>
            <NodeChip kind={fact.linked_entity_type} label={linkedName || fact.linked_entity_id}
              onClick={() => onNavigate({ kind: fact.linked_entity_type as "project" | "meeting" | "person", id: fact.linked_entity_id! })} />
          </ChipRow>
        </Section>
      )}

      {fact.state === "review" && (
        <Section label="Resolve this guess">
          <div style={{ fontSize: 12, color: "var(--t2)", marginBottom: 8 }}>
            {linkedName ? <>Did you mean <b style={{ color: "var(--t1)" }}>{linkedName}</b>?</> : "A structured match was guessed for this fact."}
          </div>
          {error && <ErrorNote message={error} />}
          <div style={{ display: "flex", gap: 8 }}>
            <button disabled={busy} onClick={() => void resolve(true)}
              style={{ fontSize: 10.5, padding: "5px 11px", borderRadius: 6, border: "1px solid var(--green)", color: "var(--green)", background: "var(--panel2)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1 }}>
              ✓ Yes, link it
            </button>
            <button disabled={busy} onClick={() => void resolve(false)}
              style={{ fontSize: 10.5, padding: "5px 11px", borderRadius: 6, border: "1px solid var(--danger)", color: "var(--danger)", background: "var(--panel2)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1 }}>
              ✗ No, leave unlinked
            </button>
          </div>
        </Section>
      )}
    </div>
  );
}

// ── Review queue ─────────────────────────────────────────────────────────────────────────
function ReviewCard({ fact, onResolved }: { fact: ReviewFact; onResolved: (factId: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resolve = useCallback(async (confirm: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await resolveFact(fact.fact_id, confirm);
      onResolved(fact.fact_id);
    } catch (e: unknown) {
      setError(presentError(e).headline);
    } finally {
      setBusy(false);
    }
  }, [fact.fact_id, onResolved]);

  return (
    <div style={{ background: "var(--panel)", border: "1px solid var(--pink)", borderRadius: 9, padding: "12px 16px", marginBottom: 10 }}>
      <div style={{ fontSize: 12.5, color: "var(--t1)", marginBottom: 8 }}>
        📄 From <b>{fact.source_filename || `document ${fact.source_document_id}`}</b>: &ldquo;<b>{fact.subject_text}</b> → {fact.relationship} → {fact.object_text}&rdquo;
        {fact.guessed_match_name && <> — did you mean <b>{fact.guessed_match_name}</b>?</>}
        {" "}<span style={{ fontFamily: "var(--mono)", fontSize: 10.5, color: "var(--t3)" }}>({Math.round(fact.confidence_score * 100)}%)</span>
      </div>
      {error && <ErrorNote message={error} />}
      <div style={{ display: "flex", gap: 8 }}>
        <button disabled={busy} onClick={() => void resolve(true)}
          style={{ fontSize: 10.5, padding: "5px 11px", borderRadius: 6, border: "1px solid var(--green)", color: "var(--green)", background: "var(--panel2)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1 }}>
          ✓ Yes, link it
        </button>
        <button disabled={busy} onClick={() => void resolve(false)}
          style={{ fontSize: 10.5, padding: "5px 11px", borderRadius: 6, border: "1px solid var(--danger)", color: "var(--danger)", background: "var(--panel2)", cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1 }}>
          ✗ No, leave unlinked
        </button>
      </div>
    </div>
  );
}

function ReviewQueueView({ onResolvedAny }: { onResolvedAny: () => void }) {
  const [facts, setFacts] = useState<ReviewFact[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setFacts(await factsReview());
    } catch (e: unknown) {
      setError(presentError(e).headline);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const handleResolved = useCallback((factId: string) => {
    setFacts((prev) => prev?.filter((f) => f.fact_id !== factId) ?? prev);
    onResolvedAny();
  }, [onResolvedAny]);

  return (
    <div>
      <EntityHeader icon="⏳" title="Review Queue"
        sub="Medium-confidence facts, extracted automatically during document ingestion, waiting for a human to confirm the link. Runs entirely in the background — no live chat involved." />
      {error && <ErrorNote message={error} />}
      {!facts ? <Loading /> : facts.length === 0
        ? <Empty>Nothing pending — all facts are either confidently linked or confirmed unlinked.</Empty>
        : facts.map((f) => <ReviewCard key={f.fact_id} fact={f} onResolved={handleResolved} />)}
    </div>
  );
}

// ── main center panel (kind "knowledgeGraph") ────────────────────────────────────────────
function GraphPanel() {
  const [home, setHome] = useState<GraphHome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<Crumb[]>([]);

  const loadHome = useCallback(async () => {
    try {
      setHome(await graphHome());
      setError(null);
    } catch (e: unknown) {
      setError(presentError(e).headline);
    }
  }, []);

  useEffect(() => { void loadHome(); }, [loadHome]);

  const goHome = useCallback(() => setHistory([]), []);
  const goTo = useCallback((i: number) => setHistory((prev) => prev.slice(0, i + 1)), []);
  const navigate = useCallback((c: Crumb) => setHistory((prev) => [...prev, c]), []);
  const openReviewQueue = useCallback(() => setHistory([{ kind: "review" }]), []);

  const pendingCount = useMemo(() => home?.facts.filter((f) => f.state === "review").length ?? 0, [home]);

  const cur = history[history.length - 1];

  return (
    <div style={{ height: "100%", overflowY: "auto", background: "var(--bg)" }}>
      <div style={{ maxWidth: 760, margin: "0 auto", padding: 24 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 4 }}>
          <div style={{ fontSize: 18, color: "var(--t1)", fontWeight: 500 }}>Graph</div>
          <button onClick={openReviewQueue}
            style={{
              display: "flex", alignItems: "center", gap: 6, padding: "6px 12px", borderRadius: 999, fontSize: 12,
              border: `1px solid ${pendingCount > 0 ? "var(--pink)" : "var(--line2)"}`, color: pendingCount > 0 ? "var(--pink)" : "var(--t3)",
              background: "var(--panel)", cursor: "pointer",
            }}>
            ⏳ Review queue{pendingCount > 0 ? ` (${pendingCount})` : ""}
          </button>
        </div>
        <div style={{ fontSize: 13, color: "var(--t3)", marginBottom: 16 }}>
          People, meetings, projects, and the decisions/facts connecting them — click any chip to explore.
        </div>

        <Breadcrumb history={history} home={home} onHome={goHome} onJump={goTo} />

        {error && <ErrorNote message={error} />}
        {!home ? <Loading /> : !cur ? <GraphHomeView home={home} onNavigate={navigate} />
          : cur.kind === "review" ? <ReviewQueueView onResolvedAny={() => void loadHome()} />
          : cur.kind === "list" ? <ListView listType={cur.listType} home={home} onNavigate={navigate} />
          : cur.kind === "person" ? <PersonView personId={cur.id} onNavigate={navigate} />
          : cur.kind === "meeting" ? <MeetingView meetingId={cur.id} home={home} onNavigate={navigate} />
          : cur.kind === "project" ? <ProjectView projectId={cur.id} onNavigate={navigate} />
          : cur.kind === "decision" ? <DecisionView decision={cur.data} home={home} onNavigate={navigate} />
          : cur.kind === "action" ? <ActionView action={cur.data} home={home} onNavigate={navigate} />
          : <FactView fact={cur.data} home={home} onNavigate={navigate} onResolvedAny={() => void loadHome()} />}
      </div>
    </div>
  );
}

function GraphTab() {
  return <GraphPanel />;
}

registerTab("knowledgeGraph", GraphTab);
// No registerList here anymore — GraphNav (exported above) is rendered inside Knowledge's own
// panel (workspace.tsx) instead of appearing as its own top-level rail item. The registerTab
// above is unchanged: opening GRAPH_BOARD still opens this exact same center panel.

// Re-exported for tests/other surfaces that may want the raw types without importing the API
// module directly (mirrors documents.tsx's own export shape).
export type { Meeting, Person, Project, Decision, ActionItem, Fact };
