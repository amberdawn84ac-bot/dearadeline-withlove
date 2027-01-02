import { NextRequest, NextResponse } from 'next/server';
import crypto from 'node:crypto';
import { coppaVerificationUrl, logCoppaEmailFailure, sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { resolveBrainBaseUrl } from '@/lib/server/brain-url';
import { consentRelaySecret } from '@/lib/server/consent-relay';
import { AUTH_COOKIE_NAME, jwtSubject, sessionCookieOptions } from '@/lib/server/session-cookie';

const BRAIN_URL = resolveBrainBaseUrl();
const COOKIE_MAX_AGE = 30 * 24 * 60 * 60;
const NO_STORE = { 'Cache-Control': 'private, no-store' };
function sessionJson(body: unknown, init?: ResponseInit) {
  const headers = new Headers(init?.headers);
  headers.set('Cache-Control', NO_STORE['Cache-Control']);
  return NextResponse.json(body, { ...init, headers });
}

function setSessionCookie(response: NextResponse, request: NextRequest, token: string) {
  response.cookies.set({
    ...sessionCookieOptions(request, COOKIE_MAX_AGE),
    value: token,
  });
}

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => ({}));
  const mode = payload?.mode === 'register' ? 'register' : payload?.mode === 'login' ? 'login' : null;
  if (!mode) {
    return sessionJson({ detail: 'Invalid authentication mode.' }, { status: 400 });
  }

  const requiresParentVerification = mode === 'register' && payload?.age_band === 'UNDER_13';

  // Do not reserve a locked learner account when the consent message cannot
  // be delivered. Parent-created and parent-claimed accounts do not use this
  // self-registration path.
  const relaySecret = requiresParentVerification ? consentRelaySecret() : null;
  if (requiresParentVerification && (!process.env.RESEND_API_KEY || !relaySecret)) {
    return sessionJson(
      { detail: 'Learner self-registration is temporarily unavailable. A parent can create or connect the learner from the parent dashboard.' },
      { status: 503 },
    );
  }

  const body = { ...payload };
  delete body.mode;
  // Never allow a browser-provided raw consent token to cross this relay.
  delete body.parent_verification_token;
  // Use the same contact for both persistence and delivery. Brain stores the
  // trimmed guardian name and lowercase email, so keep the two in sync.
  if (requiresParentVerification) {
    if (typeof body.parent_name === 'string') body.parent_name = body.parent_name.trim();
    if (typeof body.parent_email === 'string') body.parent_email = body.parent_email.trim().toLowerCase();
  }
  const consentToken = requiresParentVerification ? crypto.randomBytes(32).toString('hex') : null;
  if (consentToken) body.parent_verification_token = consentToken;

  let upstream: Response;
  try {
    upstream = await fetch(`${BRAIN_URL}/auth/student/${mode}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(relaySecret ? { 'X-Adeline-Consent-Relay': relaySecret } : {}),
      },
      body: JSON.stringify(body),
      cache: 'no-store',
      redirect: 'error',
    });
  } catch {
    console.error('[student-auth] Brain auth service unavailable');
    return sessionJson(
      { detail: 'Account service is temporarily unavailable. Please try again in a moment.' },
      { status: 503 },
    );
  }

  const data = await upstream.json().catch(() => ({ detail: 'Authentication failed.' }));
  if (!upstream.ok) {
    // Pydantic may echo invalid inputs in a structured error response. Never
    // expose the one-time server-generated token to the registering browser.
    if (requiresParentVerification) {
      const detail = typeof data?.detail === 'string' && consentToken && !data.detail.includes(consentToken)
        ? data.detail : 'Learner registration could not be completed.';
      return sessionJson({ detail }, { status: upstream.status });
    }
    return sessionJson(data, { status: upstream.status });
  }

  if (requiresParentVerification && data?.requires_parent_verification !== true) {
    return sessionJson({ detail: 'Parental verification could not be started.' }, { status: 502 });
  }
  if (mode === 'register' && data?.requires_parent_verification) {
    if (!consentToken) return sessionJson({ detail: 'Parental verification could not be started.' }, { status: 502 });
    try {
      await sendCoppaVerificationEmail({
        parentEmail: String(body.parent_email),
        parentName: String(body.parent_name),
        studentName: String(body.display_name),
        verifyUrl: coppaVerificationUrl(consentToken),
      });
    } catch (error) {
      logCoppaEmailFailure('registration', error);
      return sessionJson({ detail: 'The account was reserved, but the parental verification email could not be sent.' }, { status: 502 });
    }
    return sessionJson({
      ok: true,
      student_id: data.student_id,
      requires_parent_verification: true,
    });
  }

  if (typeof data?.token !== 'string') {
    return sessionJson({ detail: 'Authentication service returned an invalid session.' }, { status: 502 });
  }

  const response = sessionJson({
    ok: true,
    student_id: data.student_id,
    user: data.user,
  });
  setSessionCookie(response, request, data.token);
  return response;
}

export async function GET(request: NextRequest) {
  const cookie = request.cookies.get(AUTH_COOKIE_NAME)?.value;
  const dashboard = request.nextUrl.searchParams.get('dashboard') === '1';
  const refreshOnly = dashboard && request.nextUrl.searchParams.get('refresh') === '1';
  // A refreshed Supabase session may replace its own stale cookie, never a
  // different active account on a shared device. Brain still validates it.
  const bearer = dashboard ? request.headers.get('authorization')?.match(/^Bearer (\S+)$/i)?.[1] : undefined;
  const sameAccount = bearer && cookie && jwtSubject(cookie) && jwtSubject(cookie) === jwtSubject(bearer);
  // Background refresh must never create a new session or replace a learner.
  if (refreshOnly && !sameAccount) return sessionJson({ ok: false }, { status: 409 });
  const token = (sameAccount || !cookie) && bearer ? bearer : cookie;
  if (!token) {
    return sessionJson({ ok: false }, { status: 401 });
  }

  const authHeaders = { Authorization: `Bearer ${token}` };
  const endpoint = dashboard ? 'dashboard' : 'session';
  let session: Response;
  try {
    session = await fetch(`${BRAIN_URL}/brain/auth/${endpoint}`, {
      headers: authHeaders,
      cache: 'no-store',
    });
  } catch {
    return sessionJson({ ok: false }, { status: 503 });
  }
  if (!session.ok) {
    if (session.status !== 401) {
      return sessionJson({ ok: false }, { status: session.status === 403 ? 403 : 503 });
    }
    // GET is read-only on failure: a late response must not delete a newer login.
    return sessionJson({ ok: false }, { status: 401 });
  }

  const sessionData = await session.json().catch(() => null);
  const studentId = sessionData?.user_id;
  if (typeof studentId !== 'string' || !studentId || jwtSubject(token) !== studentId) {
    return sessionJson({ ok: false }, { status: 503 });
  }
  if (refreshOnly && sessionData.role !== 'PARENT') {
    return sessionJson({ ok: false }, { status: 403 });
  }

  if (dashboard && sessionData.role === 'PARENT') {
    const response = sessionJson(
      { ok: true, parent: { id: studentId, name: sessionData.name || 'Parent' } },
      { headers: { 'Cache-Control': 'private, no-store' } },
    );
    if (token !== cookie) {
      response.cookies.set({ ...sessionCookieOptions(request, 7 * 24 * 60 * 60), value: token });
    }
    return response;
  }
  if (dashboard && (sessionData.role !== 'STUDENT' || token !== cookie)) {
    return sessionJson({ ok: false }, { status: 403 });
  }

  let profileResponse: Response;
  try {
    profileResponse = await fetch(`${BRAIN_URL}/students/${encodeURIComponent(studentId)}/profile`, {
      headers: authHeaders,
      cache: 'no-store',
    });
  } catch {
    return sessionJson({ ok: false }, { status: 503 });
  }
  if (!profileResponse.ok) {
    if (profileResponse.status >= 500) return sessionJson({ ok: false }, { status: 503 });
    // A valid parent session is not a student session. Do not clear the shared
    // auth cookie; simply tell student-only consumers that no learner is active.
    return sessionJson({ ok: false }, { status: 403 });
  }
  const profile = await profileResponse.json().catch(() => null);
  if (!profile || typeof profile !== 'object') return sessionJson({ ok: false }, { status: 503 });

  return sessionJson({
    ok: true,
    student_id: studentId,
    user: {
      id: studentId,
      name: profile?.name ?? profile?.display_name ?? 'Student',
      display_name: profile?.name ?? profile?.display_name ?? 'Student',
      gradeLevel: profile?.grade_level ?? '8',
      grade_level: profile?.grade_level ?? '8',
      interests: [],
      learningStyle: null,
      state: null,
      onboardingComplete: true,
      linkCode: profile?.link_code ?? '',
      link_code: profile?.link_code ?? '',
      parentId: profile?.parent_id ?? null,
      parent_id: profile?.parent_id ?? null,
      parentDisplayName: profile?.parent_display_name ?? null,
      parent_display_name: profile?.parent_display_name ?? null,
    },
  });
}

export async function DELETE(request: NextRequest) {
  const response = sessionJson({ ok: true });
  response.cookies.set({
    ...sessionCookieOptions(request, 0),
    value: '',
  });
  return response;
}

