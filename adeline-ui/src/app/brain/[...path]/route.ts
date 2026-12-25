import { cookies } from 'next/headers';
import { jwtSubject } from '@/lib/server/session-cookie';
import { NextRequest } from 'next/server';
import { resolveBrainBaseUrl } from '@/lib/server/brain-url';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const BRAIN_URL = resolveBrainBaseUrl();

const REQUEST_HEADERS = [
  'accept',
  'content-type',
  'last-event-id',
] as const;

const RESPONSE_HEADERS = [
  'cache-control',
  'content-disposition',
  'content-type',
  'etag',
  'last-modified',
  'retry-after',
] as const;

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const cookieStore = await cookies();
  const studentToken = cookieStore.get('auth_token')?.value;
  const familyBoard = (path[0]==='unit-maps'||['api/opportunities/board','study'].includes(path.join('/'))) && request.headers.has('authorization');
  if (familyBoard && path[0] === 'unit-maps' && studentToken) {
    const supplied = request.headers.get('authorization')?.match(/^Bearer (\S+)$/i)?.[1];
    // A background Supabase session must never open another account's shelf.
    // Identity comparison only rejects a mismatch. Brain verifies every token.
    if (!supplied || (supplied !== studentToken && (!jwtSubject(studentToken) || jwtSubject(supplied) !== jwtSubject(studentToken)))) {
      return Response.json({ detail: 'Your active account changed. Reopen the dashboard.' }, { status: 403 });
    }
  }
  const authorization = studentToken && !familyBoard
    ? `Bearer ${studentToken}`
    : request.headers.get('authorization');

  const headers = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (authorization) headers.set('authorization', authorization);

  const upstreamUrl = new URL(`${BRAIN_URL}/brain/${path.map(encodeURIComponent).join('/')}`);
  request.nextUrl.searchParams.forEach((value, key) => upstreamUrl.searchParams.append(key, value));

  const hasBody = request.method !== 'GET' && request.method !== 'HEAD';
  // Buffer the request body. Passing request.body as a stream with duplex:
  // 'half' often arrives empty at Railway (parent sign-in POSTed JSON and
  // Brain saw no token). Lesson/SSE responses still stream below.
  const body = hasBody ? await request.arrayBuffer() : undefined;
  const upstream = await fetch(upstreamUrl, {
    method: request.method,
    headers,
    body: body && body.byteLength > 0 ? body : undefined,
    cache: 'no-store',
    redirect: 'manual',
  });

  const responseHeaders = new Headers();
  for (const name of RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
