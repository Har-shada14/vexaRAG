/**
 * GET /api/dashboard — Aggregates real data for authenticated Vexa user
 *
 * Uses the authenticated user's Vexa token (from httpOnly cookies) to fetch
 * their real meetings, people, projects from the knowledge-graph service.
 *
 * Returns:
 * {
 *   user: { name, email, initials }
 *   stats: [ { key, label, value, accent } ]
 *   meetings: [ { title, meta, status, id, platform, summary, decisions, action_items } ]
 *   actions: [ { text, owner, id, done } ]
 *   quickActions: [ { label, goto } ]
 * }
 */
import { NextResponse } from 'next/server';
import { cookies } from 'next/headers';
import { getCurrentAuthenticatedUser } from '@/lib/auth-context';

export const dynamic = 'force-dynamic';

const NO_STORE = { 'Cache-Control': 'no-store, no-cache, must-revalidate' } as const;

function kgBase(): string {
  return (process.env.KNOWLEDGE_GRAPH_SERVICE_URL || 'http://127.0.0.1:9108').replace(/\/+$/, '');
}

export async function GET(req: Request) {
  try {
    // Step 1: Authenticate the user using the authentication boundary
    const user = await getCurrentAuthenticatedUser();

    if (!user.ok) {
      return NextResponse.json(
        { error: user.error },
        { status: user.status, headers: NO_STORE }
      );
    }

    // Step 2: Get the Vexa token from httpOnly cookies (server-side only)
    const cookieStore = await cookies();
    const vexaToken = cookieStore.get('vexa-token')?.value;

    if (!vexaToken) {
      return NextResponse.json(
        { error: 'No authenticated session' },
        { status: 401, headers: NO_STORE }
      );
    }

    const token = vexaToken;

    // Fetch meetings from knowledge-graph service
    const meetingsResp = await fetch(`${kgBase()}/meetings`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(10000),
      headers: { 'Authorization': `Bearer ${token}` },
    }).catch(() => null);

    const meetings = meetingsResp && meetingsResp.ok
      ? await meetingsResp.json().catch(() => [])
      : [];

    // Fetch graph data (people, projects, entities)
    const graphResp = await fetch(`${kgBase()}/graph`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(10000),
      headers: { 'Authorization': `Bearer ${token}` },
    }).catch(() => null);

    const graphData = graphResp && graphResp.ok
      ? await graphResp.json().catch(() => ({}))
      : {};

    // Step 3: Use authenticated user identity (already validated by authentication boundary)
    const userEmail = user.email;
    const userName = user.name || user.email.split('@')[0];
    const userInitials = userName.substring(0, 2).toUpperCase();

    // Transform meetings into dashboard format
    const dashboardMeetings = meetings.map((m: any) => ({
      title: m.title || `Meeting ${m.meeting_id}`,
      meta: `${new Date(m.date).toLocaleDateString()} · ${m.platform || 'unknown'}`,
      status: 'completed',
      id: m.meeting_id,
      platform: m.platform,
      summary: m.summary || '',
      decisions: m.decisions || [],
      action_items: m.action_items || [],
    }));

    // Calculate stats
    const allActions = meetings.flatMap((m: any) => m.action_items || []);
    const people = graphData.people || [];
    const projects = graphData.projects || [];

    const stats = [
      {
        key: 'meetings',
        label: 'Meetings this month',
        value: meetings.length,
        accent: 'teal',
        goto: 'graph',
      },
      {
        key: 'actions',
        label: 'Open action items',
        value: allActions.length,
        accent: 'coral',
        goto: 'graph',
      },
      {
        key: 'sources',
        label: 'People indexed',
        value: people.length,
        accent: 'violet',
        goto: 'sources',
      },
      {
        key: 'projects',
        label: 'Projects tracked',
        value: projects.length,
        accent: 'teal',
        goto: 'graph',
      },
    ];

    // Transform actions
    const actions = allActions.map((item: any, idx: number) => ({
      text: typeof item === 'string' ? item : item.description || item.title || `Action ${idx + 1}`,
      owner: typeof item === 'object' ? (item.owner || item.assigned_to || 'Team') : 'Team',
      done: false,
      id: idx,
    }));

    // Quick actions (static for now, same in all dashboards)
    const quickActions = [
      { label: 'Upload a document', goto: 'sources' },
      { label: 'Ask Enterprise Brain', goto: 'chat' },
      { label: 'Open Knowledge Graph', goto: 'graph' },
      { label: 'Review pending facts', goto: 'graph' },
    ];

    return NextResponse.json(
      {
        user: {
          name: userName,
          email: userEmail,
          initials: userInitials,
        },
        stats,
        meetings: dashboardMeetings.slice(0, 5),
        actions: actions.slice(0, 5),
        quickActions,
        graphStats: [
          { label: 'Meetings', value: meetings.length },
          { label: 'People', value: people.length },
          { label: 'Projects', value: projects.length },
          { label: 'Facts', value: allActions.length },
        ],
      },
      { status: 200, headers: NO_STORE }
    );
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Dashboard data fetch failed';
    console.error('Dashboard error:', message);
    return NextResponse.json(
      { error: message },
      { status: 502, headers: NO_STORE }
    );
  }
}
