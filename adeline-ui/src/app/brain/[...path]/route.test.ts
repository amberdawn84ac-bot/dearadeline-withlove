import { afterEach, describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';

vi.mock('next/headers', () => ({
  cookies: async () => ({
    get: (name: string) => (name === 'auth_token' ? { value: 'cookie-jwt' } : undefined),
  }),
}));

import { GET, POST } from './route';

describe('Brain proxy request body', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it.each(['unit-maps/outline', 'api/opportunities/board', 'study', 'api/reading-session', 'family/feed', 'api/onboarding', 'learning-plan/child/today'])('rejects a family request with a different browser identity (%s)', async path => {
    const upstream = vi.fn();
    vi.stubGlobal('fetch', upstream);
    const request = new NextRequest('http://localhost/brain/' + path, {
      method: 'POST', headers: { authorization: 'Bearer another-session' }, body: '{}',
    });
    const response = await POST(request, { params: Promise.resolve({ path: path.split('/') }) });
    expect(response.status).toBe(403);
    expect(upstream).not.toHaveBeenCalled();
  });

  it('rejects a stale dashboard expected identity before sending any upstream request', async () => {
    const upstream = vi.fn();
    vi.stubGlobal('fetch', upstream);
    const request = new NextRequest('http://localhost/brain/api/reading-session', {
      headers: { 'x-adeline-expected-account': 'previous-child' },
    });
    const response = await GET(request, { params: Promise.resolve({ path: ['api', 'reading-session'] }) });
    expect(response.status).toBe(409);
    expect(response.headers.get('cache-control')).toBe('private, no-store');
    expect(upstream).not.toHaveBeenCalled();
  });

  it('never exposes an upstream public cache policy on authenticated data', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ ok: true }, {
      headers: { 'cache-control': 'public, max-age=3600', etag: 'private-version' },
    })));
    const response = await GET(new NextRequest('http://localhost/brain/api/reading-session'),
      { params: Promise.resolve({ path: ['api', 'reading-session'] }) });
    expect(response.headers.get('cache-control')).toBe('private, no-store');
    expect(response.headers.get('etag')).toBeNull();
  });

  it('forwards a buffered JSON body instead of an empty stream', async () => {
    const fetchMock = vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>(async () =>
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const request = new NextRequest('http://localhost/brain/auth/parent/bootstrap', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ name: 'Amber' }),
    });

    const response = await POST(request, { params: Promise.resolve({ path: ['auth', 'parent', 'bootstrap'] }) });
    expect(response.status).toBe(200);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain('/brain/auth/parent/bootstrap');
    expect((init as RequestInit & { duplex?: string } | undefined)?.duplex).toBeUndefined();
    const forwarded = init?.body;
    const text = typeof forwarded === 'string'
      ? forwarded
      : forwarded instanceof ArrayBuffer
        ? new TextDecoder().decode(forwarded)
        : forwarded instanceof Uint8Array
          ? new TextDecoder().decode(forwarded)
          : forwarded
            ? await new Response(forwarded as BodyInit).text()
            : '';
    expect(text).toBe(JSON.stringify({ name: 'Amber' }));
  });
});
