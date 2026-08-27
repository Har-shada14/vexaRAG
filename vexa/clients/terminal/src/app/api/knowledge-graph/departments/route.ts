/**
 * Proxy endpoint for knowledge-graph departments API
 * Avoids CORS issues by making the call server-side
 */

export async function GET(req: Request) {
  try {
    const authHeader = req.headers.get('authorization');
    const response = await fetch('http://localhost:9108/api/knowledge-graph/departments', {
      method: 'GET',
      headers: authHeader ? { 'Authorization': authHeader } : {},
    });

    if (!response.ok) {
      return Response.json({ error: 'Failed to fetch departments' }, { status: response.status });
    }

    const data = await response.json();
    return Response.json(data);
  } catch (error) {
    return Response.json({ error: 'Knowledge-graph service unavailable' }, { status: 503 });
  }
}
