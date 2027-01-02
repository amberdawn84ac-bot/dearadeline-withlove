/**
 * /api/coppa — COPPA parental verification
 *
 * POST /api/coppa  — generate token, send verification email to parent
 * POST /api/coppa with action=approve — explicitly approve the current notice
 * GET never activates an account. Email links lead to the review screen.
 *
 * Email sent via Resend (RESEND_API_KEY env var).
 * Token is a 32-byte hex string, expires in 72 hours.
 */

import { NextRequest, NextResponse } from "next/server";
import crypto from "node:crypto";
import { coppaVerificationUrl, logCoppaEmailFailure, sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { resolveBrainBaseUrl } from '@/lib/server/brain-url';
import { consentRelaySecret } from '@/lib/server/consent-relay';

const BRAIN_URL = resolveBrainBaseUrl();
const PRIVACY_NOTICE_VERSION = '2026-08-23';
const NO_STORE = { 'Cache-Control': 'private, no-store' };

// ── POST — request parent verification or explicitly approve ─────────────────
export async function POST(req: NextRequest): Promise<NextResponse> {
  let body: {
    action?: unknown; token?: unknown; consent?: unknown; privacyNoticeVersion?: unknown;
    studentId?: string; studentName?: string; parentName?: string; parentEmail?: string;
  };
  try {
    body = await req.json() as typeof body;
    if (!body || typeof body !== 'object' || Array.isArray(body)) throw Error('Invalid JSON object');
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400, headers: NO_STORE });
  }
  if (body.action === 'approve') {
    return approveConsent(body);
  }
  // Preserve the existing token request for onboarding, but never interpret an
  // incomplete approval payload as a request to issue a new token.
  if (body.action !== undefined || body.token !== undefined || body.consent !== undefined || body.privacyNoticeVersion !== undefined) {
    return NextResponse.json({ error: 'Invalid verification request.' }, { status: 422, headers: NO_STORE });
  }
  const relaySecret = consentRelaySecret();
  if (!process.env.RESEND_API_KEY || !relaySecret) {
    return NextResponse.json({ error: 'Parental verification email is not configured.' }, { status: 503 });
  }
  // Require auth
  const authHeader = req.headers.get("Authorization") ?? "";
  if (!authHeader.startsWith("Bearer ")) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const { studentId } = body;
  if (typeof studentId !== 'string' || !studentId) {
    return NextResponse.json({ error: "studentId required" }, { status: 422 });
  }

  // Generate token
  const token   = crypto.randomBytes(32).toString("hex");
  const expires = new Date(Date.now() + 72 * 60 * 60 * 1000); // 72 hours

  // Store token in DB via brain API
  let destination: { studentName: string; parentName: string; parentEmail: string };
  try {
    const dbRes = await fetch(`${BRAIN_URL}/api/coppa/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: authHeader, 'X-Adeline-Consent-Relay': relaySecret },
      body: JSON.stringify({ studentId, token, expiresAt: expires.toISOString() }),
      cache: 'no-store',
      redirect: 'error',
    });
    if (!dbRes.ok) {
      if (dbRes.status === 429) {
        return NextResponse.json(
          { error: 'Please wait 15 minutes before requesting another approval link. A previous link may still be valid.' },
          { status: 429, headers: { ...NO_STORE, 'Retry-After': '900' } },
        );
      }
      if ([401, 403, 404, 422, 503].includes(dbRes.status)) {
        return NextResponse.json({ error: 'Parental verification could not be started.' }, { status: dbRes.status, headers: NO_STORE });
      }
      throw new Error('Brain token store failed.');
    }
    const data = await dbRes.json();
    if (data?.ok !== true || typeof data.studentName !== 'string' || !data.studentName.trim() ||
        typeof data.parentName !== 'string' || !data.parentName.trim() ||
        typeof data.parentEmail !== 'string' || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.parentEmail.trim())) {
      throw new Error('Brain token store did not return a valid saved contact.');
    }
    destination = { studentName: data.studentName, parentName: data.parentName, parentEmail: data.parentEmail.trim() };
  } catch {
    console.error("[COPPA POST] token store failed");
    return NextResponse.json({ error: "Failed to generate verification token" }, { status: 502 });
  }

  // Send email
  const verifyUrl = coppaVerificationUrl(token);
  try {
    await sendCoppaVerificationEmail({ ...destination, verifyUrl });
  } catch (error) {
    logCoppaEmailFailure('onboarding', error);
    return NextResponse.json({ error: 'Parental verification email could not be sent.' }, { status: 502 });
  }

  return NextResponse.json({ ok: true, emailSent: true });
}

// ── GET — explicitly nonmutating; crawlers and email scanners cannot approve ──
export async function GET(): Promise<NextResponse> {
  return NextResponse.json({ error: 'Open the parent review link and explicitly approve the notice.' }, {
    status: 405, headers: { ...NO_STORE, Allow: 'POST' },
  });
}

async function approveConsent(body: { token?: unknown; consent?: unknown; privacyNoticeVersion?: unknown }): Promise<NextResponse> {
  const { token, consent, privacyNoticeVersion } = body;
  if (typeof token !== 'string' || !/^[a-f0-9]{64}$/.test(token) ||
      consent !== true || privacyNoticeVersion !== PRIVACY_NOTICE_VERSION) {
    return NextResponse.json({ error: 'An approval token and explicit consent to the current notice are required.' }, {
      status: 422, headers: NO_STORE,
    });
  }

  try {
    const res = await fetch(`${BRAIN_URL}/api/coppa/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, consent, privacyNoticeVersion }),
      cache: 'no-store',
    });

    if (res.status === 404) {
      return NextResponse.json({ error: "Token not found or already used" }, { status: 404, headers: NO_STORE });
    }
    if (res.status === 410) {
      return NextResponse.json({ error: "Verification link has expired" }, { status: 410, headers: NO_STORE });
    }
    if (!res.ok) {
      throw new Error(`Brain verify failed: ${res.status}`);
    }

    const data = await res.json() as { ok?: boolean; studentId?: string };
    if (data.ok !== true || typeof data.studentId !== 'string' || !data.studentId) {
      throw Error('Invalid approval result');
    }
    return NextResponse.json({ ok: true, studentId: data.studentId }, { headers: NO_STORE });
  } catch {
    console.error("[COPPA POST] verify failed");
    return NextResponse.json({ error: "Verification failed" }, { status: 502, headers: NO_STORE });
  }
}



