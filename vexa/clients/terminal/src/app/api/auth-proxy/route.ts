/**
 * Auth proxy endpoint to forward requests to custom-backend auth service
 * Avoids CORS issues by making the call server-side
 */

export async function POST(req: Request) {
  try {
    const body = await req.json();

    const response = await fetch('http://localhost:9101/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      return Response.json({ error: 'Invalid credentials' }, { status: 401 });
    }

    const data = await response.json();
    return Response.json(data);
  } catch (error) {
    return Response.json({ error: 'Auth service unavailable' }, { status: 503 });
  }
}
