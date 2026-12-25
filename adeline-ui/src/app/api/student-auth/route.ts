import { NextRequest, NextResponse } from 'next/server';
import crypto from 'node:crypto';
import { coppaVerificationUrl, sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { resolveBrainBaseUrl } from '@/lib/server/brain-url';
import { AUTH_COOKIE_NAME, jwtSubject, sessionCookieOptions } from '@/lib/server/session-cookie';

const BRAIN_URL = resolveBrainBaseUrl();
const COOKIE_MAX_AGE = 30 * 24 * 60 * 60;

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
    return NextResponse.json({ detail: 'Invalid authentication mode.' }, { status: 400 });
  }

  const requiresParentVerification = mode === 'register' && payload?.age_band === 'UNDER_13';

  // Do not reserve a locked learner account when the consent message cannot
  // be delivered. Parent-created and parent-claimed accounts do not use this
  // self-registration path.
  if (requiresParentVerification && !process.env.RESEND_API_KEY) {
    return NextResponse.json(
      { detail: 'Learner self-registration is temporarily unavailable. A parent can create or connect the learner from the parent dashboard.' },
      { status: 503 },
    );
  }

  const body = { ...payload };
  delete body.mode;
  const consentToken = requiresParentVerification ? crypto.randomBytes(32).toString('hex') : null;
  if (consentToken) body.parent_verification_token = consentToken;

  let upstream: Response;
  try {
    upstream = await fetch(`${BRAIN_URL}/auth/student/${mode}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      cache: 'no-store',
    });
  } catch (error) {
    console.error('[student-auth] Brain auth service unavailable', error);
    return NextResponse.json(
      { detail: 'Account service is temporarily unavailable. Please try again in a moment.' },
      { status: 503 },
    );
  }

  const data = await upstream.json().catch(() => ({ detail: 'Authentication failed.' }));
  if (!upstream.ok) {
    return NextResponse.json(data, { status: upstream.status });
  }

  if (mode === 'register' && data.requires_parent_verification) {
    if (!consentToken) return NextResponse.json({ detail: 'Parental verification could not be started.' }, { status: 502 });
    try {
      await sendCoppaVerificationEmail({
        parentEmail: String(body.parent_email),
        parentName: String(body.parent_name),
        studentName: String(body.display_name),
        verifyUrl: coppaVerificationUrl(consentToken),
      });
    } catch (error) {
      console.error('[student-auth] Parental verification email failed', error);
      return NextResponse.json({ detail: 'The account was reserved, but the parental verification email could not be sent.' }, { status: 502 });
    }
    return NextResponse.json({
      ok: true,
      student_id: data.student_id,
      requires_parent_verification: true,
    });
  }

  if (typeof data?.token !== 'string') {
    return NextResponse.json({ detail: 'Authentication service returned an invalid session.' }, { status: 502 });
  }

  const response = NextResponse.json({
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
  if (refreshOnly && !sameAccount) return NextResponse.json({ ok: false }, { status: 409 });
  const token = (sameAccount || !cookie) && bearer ? bearer : cookie;
  if (!token) {
    return NextResponse.json({ ok: false }, { status: 401 });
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
    return NextResponse.json({ ok: false }, { status: 503 });
  }
  if (!session.ok) {
    if (session.status !== 401) {
      return NextResponse.json({ ok: false }, { status: session.status === 403 ? 403 : 503 });
    }
    const response = NextResponse.json({ ok: false }, { status: 401 });
    // A rejected refresh candidate is not proof the existing cookie is invalid.
    if (!refreshOnly && token === cookie) {
      response.cookies.set({
        ...sessionCookieOptions(request, 0),
        value: '',
      });
    }
    return response;
  }

  const sessionData = await session.json().catch(() => null);
  const studentId = sessionData?.user_id;
  if (typeof studentId !== 'string' || !studentId || jwtSubject(token) !== studentId) {
    return NextResponse.json({ ok: false }, { status: 503 });
  }
  if (refreshOnly && sessionData.role !== 'PARENT') {
    return NextResponse.json({ ok: false }, { status: 403 });
  }

  if (dashboard && sessionData.role === 'PARENT') {
    const response = NextResponse.json(
      { ok: true, parent: { id: studentId, name: sessionData.name || 'Parent' } },
      { headers: { 'Cache-Control': 'private, no-store' } },
    );
    if (token !== cookie) {
      response.cookies.set({ ...sessionCookieOptions(request, 7 * 24 * 60 * 60), value: token });
    }
    return response;
  }
  if (dashboard && (sessionData.role !== 'STUDENT' || token !== cookie)) {
    return NextResponse.json({ ok: false }, { status: 403 });
  }

  let profileResponse: Response;
  try {
    profileResponse = await fetch(`${BRAIN_URL}/students/${encodeURIComponent(studentId)}/profile`, {
      headers: authHeaders,
      cache: 'no-store',
    });
  } catch {
    return NextResponse.json({ ok: false }, { status: 503 });
  }
  if (!profileResponse.ok) {
    if (profileResponse.status >= 500) return NextResponse.json({ ok: false }, { status: 503 });
    // A valid parent session is not a student session. Do not clear the shared
    // auth cookie; simply tell student-only consumers that no learner is active.
    return NextResponse.json({ ok: false }, { status: 403 });
  }
  const profile = await profileResponse.json().catch(() => null);
  if (!profile || typeof profile !== 'object') return NextResponse.json({ ok: false }, { status: 503 });

  return NextResponse.json({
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
  const response = NextResponse.json({ ok: true });
  response.cookies.set({
    ...sessionCookieOptions(request, 0),
    value: '',
  });
  return response;
}
