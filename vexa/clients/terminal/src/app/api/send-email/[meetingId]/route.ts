import { NextRequest, NextResponse } from 'next/server';

const EMAIL_SENDER_URL = process.env.EMAIL_SENDER_URL || 'http://host.docker.internal:9105';

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ meetingId: string }> }
) {
  try {
    const { meetingId } = await params;
    const body = await req.json();

    const response = await fetch(`${EMAIL_SENDER_URL}/send/${encodeURIComponent(meetingId)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    const data = await response.json().catch(() => ({}));

    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Proxy error:', error);
    return NextResponse.json(
      { error: 'Failed to send email' },
      { status: 500 }
    );
  }
}
