import { NextRequest, NextResponse } from 'next/server';
import { resolveBrainBaseUrl } from '@/lib/server/brain-url';
import { jwtSubject, AUTH_COOKIE_NAME, sessionCookieOptions } from '@/lib/server/session-cookie';

const BRAIN_URL = resolveBrainBaseUrl();
const COOKIE_MAX_AGE = 7 * 24 * 60 * 60;
const NO_STORE = { 'Cache-Control': 'private, no-store' };

function sessionResponse(body: object, status = 200) {
  return NextResponse.json(body, { status, headers: NO_STORE });
}

function setSessionCookie(response: NextResponse, request: NextRequest, token: string) {
  response.cookies.set({
    ...sessionCookieOptions(request, COOKIE_MAX_AGE),
    value: token,
  });
}

function clearSessionCookie(response: NextResponse, request: NextRequest) {
  response.cookies.set({
    ...sessionCookieOptions(request, 0),
    value: '',
  });
}

function familySessionError(status = 401) {
  return sessionResponse(
    { detail: status === 503
      ? 'Account service is temporarily unavailable. Please try again in a moment.'
      : 'Could not start your family session. Please try signing in again.' },
    status,
  );
}

async function verifiedSubject(upstream: Response, token: string): Promise<string | null> {
  const body = await upstream.json().catch(() => null);
  // The local decode is a consistency check, never a source of authentication.
  return body?.ok === true && typeof body.user_id === 'string' &&
    body.user_id && body.user_id === jwtSubject(token) ? body.user_id : null;
}

/** Only establish a cookie after Brain has verified the token. */
export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => ({}));
  const token = typeof payload?.token === 'string' ? payload.token.trim() : '';
  if (!token) {
    return sessionResponse({ detail: 'A sign-in token is required.' }, 400);
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${BRAIN_URL}/brain/auth/session`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
      cache: 'no-store',
    });
  } catch {
    console.error('[auth-session] Brain auth service unavailable');
    return familySessionError(503);
  }

  if (!upstream.ok) {
    return familySessionError(upstream.status === 401 || upstream.status === 403 ? upstream.status : 503);
  }
  const userId = await verifiedSubject(upstream, token);
  if (!userId) return familySessionError(503);

  const response = sessionResponse({ ok: true, user_id: userId });
  setSessionCookie(response, request, token);
  return response;
}

export async function GET(request: NextRequest) {
  const token = request.cookies.get(AUTH_COOKIE_NAME)?.value;
  if (!token) return sessionResponse({ ok: false }, 401);

  let session: Response;
  try {
    session = await fetch(`${BRAIN_URL}/brain/auth/session`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
    });
  } catch {
    console.error('[auth-session] Brain session check unavailable');
    return sessionResponse({ ok: false }, 503);
  }

  if (!session.ok) {
    const rejected = session.status === 401 || session.status === 403;
    // A read-only check may return after a different login. Do not let an
    // old response delete the new account's cookie.
    return sessionResponse({ ok: false }, rejected ? 401 : 503);
  }

  const userId = await verifiedSubject(session, token);
  return userId ? sessionResponse({ ok: true, user_id: userId }) : sessionResponse({ ok: false }, 503);
}

export async function DELETE(request: NextRequest) {
  const response = sessionResponse({ ok: true });
  clearSessionCookie(response, request);
  return response;
}
