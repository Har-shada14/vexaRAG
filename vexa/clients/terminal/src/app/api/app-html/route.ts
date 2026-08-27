import { readFile } from 'fs/promises';
import { join } from 'path';

export async function GET(req: Request) {
  try {
    const token = req.headers.get('authorization')?.split(' ')[1] ||
                  new URL(req.url).searchParams.get('token');

    if (!token) {
      // Try to get from a query param if it was passed
      return new Response('Unauthorized: No token provided', { status: 401 });
    }

    const htmlPath = join(process.cwd(), 'public', 'enterprise-brain-app.html');
    const htmlContent = await readFile(htmlPath, 'utf-8');

    return new Response(htmlContent, {
      status: 200,
      headers: {
        'Content-Type': 'text/html; charset=utf-8',
        'Cache-Control': 'no-cache, no-store, must-revalidate',
      },
    });
  } catch (error) {
    console.error('Error serving HTML:', error);
    return new Response('Failed to load Enterprise Brain', { status: 500 });
  }
}
