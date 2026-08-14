/** Data-access for the Chat surface — thin, typed calls to /api/knowledge-base/chat. Mirrors
 *  knowledge-base's app/schemas.py ChatIn/ChatOut exactly (SoC: the surface renders, this module
 *  fetches, same convention as documentsApi.ts/tokensApi.ts). */
import { getJson } from "./apiClient";

export interface Citation {
  source_type: "document" | "meeting";
  id: string;
  name: string;
  location?: string | null;
}

export interface MeetingCandidate {
  id: string;
  title: string;
  date?: string | null;
}

export interface DocumentCandidate {
  id: string;
  filename: string;
  date?: string | null;
}

export interface Candidates {
  meetings: MeetingCandidate[];
  documents: DocumentCandidate[];
}

export interface GeneratedDocument {
  filename: string;
  download_url: string;
  format: string;
}

export interface ChatResponse {
  // "not_found" — a disambiguation_text ("Other — please specify") follow-up matched nothing in
  // the known meetings/documents. No answer/candidates are set; the caller must tell the user
  // and let them retry, never guess a scope.
  status: "answered" | "ambiguous" | "not_found";
  // Always present, even for "ambiguous" — echo it back on the disambiguation follow-up so the
  // eventual resolved answer lands in the SAME thread as the question that triggered it.
  conversation_id: string;
  answer: string | null;
  citations: Citation[];
  resolved: Candidates | null;
  candidates: Candidates | null;
  generated_document: GeneratedDocument | null;
  // The persisted chat_history row's id — null for "ambiguous" (nothing is persisted for an
  // intermediate disambiguation step). Lets the UI offer delete on a live message right away.
  history_id: string | null;
}

export interface ChatRequest {
  question: string;
  // Omit to start a NEW conversation ("+ New Chat"); pass the active thread's id to continue it.
  conversation_id?: string | null;
  meeting_ids?: string[] | null;
  document_ids?: string[] | null;
  candidate_meeting_ids?: string[] | null;
  candidate_document_ids?: string[] | null;
  disambiguation_text?: string | null;
}

export async function sendChat(body: ChatRequest): Promise<ChatResponse> {
  return getJson<ChatResponse>("/api/knowledge-base/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export interface ChatHistoryEntry {
  id: string;
  question: string;
  answer: string | null;
  citations: Citation[];
  resolved_scope: Candidates | null;
  status: "answered" | "refused";
  created_at: string;
}

export interface ChatHistoryPage {
  entries: ChatHistoryEntry[];
  has_more: boolean;
}

export async function deleteChatHistory(id: string): Promise<void> {
  await getJson<{ success: boolean }>(`/api/knowledge-base/history/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export interface ConversationSummary {
  conversation_id: string;
  title: string;
  last_updated: string;
}

export interface ConversationListResponse {
  conversations: ConversationSummary[];
}

export async function listConversations(): Promise<ConversationListResponse> {
  return getJson<ConversationListResponse>("/api/knowledge-base/conversations", { cache: "no-store" });
}

/** The full thread, oldest message first — same shape as the (now-superseded) flat history
 *  page, just scoped to one conversation and never paginated (a single thread is loaded whole). */
export async function getConversation(conversationId: string): Promise<ChatHistoryPage> {
  return getJson<ChatHistoryPage>(`/api/knowledge-base/conversations/${encodeURIComponent(conversationId)}`, { cache: "no-store" });
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await getJson<{ success: boolean }>(`/api/knowledge-base/conversations/${encodeURIComponent(conversationId)}`, { method: "DELETE" });
}
