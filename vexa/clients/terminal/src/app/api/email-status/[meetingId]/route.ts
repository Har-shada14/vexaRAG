import { NextRequest, NextResponse } from 'next/server';

const EMAIL_SENDER_URL = process.env.EMAIL_SENDER_URL || 'http://host.docker.internal:9105';

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ meetingId: string }> }
) {
  const { meetingId } = await params;
  try {
    const url = `${EMAIL_SENDER_URL}/status/${encodeURIComponent(meetingId)}`;

    const response = await fetch(url, { cache: 'no-store' });
    const data = await response.json().catch(() => null);

    if (data && typeof data === 'object' && 'overall_status' in data) {
      return NextResponse.json(data, { status: 200 });
    }

    return NextResponse.json({ overall_status: 'not_sent', total_recipients: 0, sent_count: 0, meeting_id: meetingId }, { status: 200 });
  } catch {
    return NextResponse.json({ overall_status: 'not_sent', total_recipients: 0, sent_count: 0, meeting_id: meetingId }, { status: 200 });
  }
}
