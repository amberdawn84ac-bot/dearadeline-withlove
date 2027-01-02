import { after, NextRequest, NextResponse } from 'next/server';
import crypto from 'node:crypto';
import { coppaVerificationUrl, logCoppaEmailFailure, sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { resolveBrainBaseUrl } from '@/lib/server/brain-url';
import { consentRelaySecret } from '@/lib/server/consent-relay';

const BRAIN_URL = resolveBrainBaseUrl();
const NO_STORE = { 'Cache-Control': 'private, no-store' };
const MESSAGE = 'If a pending account matches, a new approval link can be sent to its saved guardian email. Check the inbox and spam folder, and allow 15 minutes before trying again.';

function accepted() {
  // Do not reveal account existence, approval, cooldown, contact or delivery.
  return NextResponse.json({ message: MESSAGE }, { status: 202, headers: NO_STORE });
}

function unavailable() {
  return NextResponse.json({ detail: 'Approval link service is temporarily unavailable. Please try again later.' }, { status: 503, headers: NO_STORE });
}

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null);
  const username = typeof payload?.username === 'string' ? payload.username.trim().toLowerCase() : '';
  const pin = typeof payload?.pin === 'string' ? payload.pin : '';
  if (!/^[a-z0-9_]{3,20}$/.test(username) || !/^[0-9]{4}$/.test(pin)) {
    return NextResponse.json({ detail: 'Enter a learner name and four-digit PIN.' }, { status: 400, headers: NO_STORE });
  }

  const relaySecret = consentRelaySecret();
  if (!relaySecret || !process.env.RESEND_API_KEY) return unavailable();

  // Schedule the entire recovery after returning a uniform response. Neither
  // PIN verification nor mail provider latency becomes an account-state oracle.
  after(() => processRecovery(username, pin, relaySecret));
  return accepted();
}

async function processRecovery(username: string, pin: string, relaySecret: string) {
  // Discard any additional browser fields, in particular contact and token.
  const token = crypto.randomBytes(32).toString('hex');
  let upstream: Response;
  try {
    upstream = await fetch(`${BRAIN_URL}/auth/student/resend-consent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Adeline-Consent-Relay': relaySecret },
      body: JSON.stringify({ username, pin, parent_verification_token: token }),
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(10_000),
    });
  } catch {
    console.error('[consent-resend] Brain service unavailable');
    return;
  }
  // No upstream account result is returned to the browser.
  if (!upstream.ok) {
    if (upstream.status !== 429) console.error('[consent-resend] Brain rejected recovery request');
    return;
  }

  const data = await upstream.json().catch(() => null);
  const delivery = data?.delivery;
  if (typeof delivery?.parent_email === 'string' && delivery.parent_email &&
      typeof delivery.parent_name === 'string' && delivery.parent_name &&
      typeof delivery.student_name === 'string' && delivery.student_name) {
    try {
      await sendCoppaVerificationEmail({
        parentEmail: delivery.parent_email,
        parentName: delivery.parent_name,
        studentName: delivery.student_name,
        verifyUrl: coppaVerificationUrl(token),
      }, AbortSignal.timeout(10_000));
    } catch (error) {
      // Rotation remains pending; retry is available after the cooldown.
      // Do not expose provider errors (which can contain private information).
      logCoppaEmailFailure('recovery', error);
    }
  }
}
