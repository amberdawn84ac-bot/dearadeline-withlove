import { NextRequest } from 'next/server';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { GET } from './route';

const token = (sub: string, version = 'sig') => 'header.' + Buffer.from(JSON.stringify({ sub })).toString('base64url') + '.' + version;
function request(cookie?: string, bearer?: string, dashboard = true, refresh = false) {
  const headers = new Headers();
  if (cookie) headers.set('cookie', 'auth_token=' + cookie);
  if (bearer) headers.set('authorization', 'Bearer ' + bearer);
  return new NextRequest('https://dearadeline.co/api/student-auth' + (dashboard ? '?dashboard=1' + (refresh ? '&refresh=1' : '') : ''), { headers });
}

describe('shared dashboard account resolution', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('uses the verified parent role without loading a learner or looking up a child', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ user_id: 'p', role: 'PARENT', name: 'Pat' }));
    vi.stubGlobal('fetch', fetcher);
    const response = await GET(request(token('p')));
    expect(await response.json()).toEqual({ ok: true, parent: { id: 'p', name: 'Pat' } });
    expect(response.headers.get('cache-control')).toContain('no-store');
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher.mock.calls[0][0]).toMatch(/\/brain\/auth\/dashboard$/);
  });

  it.each([undefined, token('p','old')])('accepts a verified fresh parent session with an absent or matching cookie (%s)', async cookie => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ user_id: 'p', role: 'PARENT' }));
    vi.stubGlobal('fetch', fetcher);
    const response = await GET(request(cookie, token('p')));
    expect(fetcher.mock.calls[0][1].headers.Authorization).toBe('Bearer ' + token('p'));
    expect((await response.json()).parent.id).toBe('p');
    expect(response.headers.get('set-cookie')).toContain('auth_token=' + token('p'));
  });

  it('keeps an active learner even with a cached Supabase parent on the device', async () => {
    const fetcher = vi.fn()
      .mockResolvedValueOnce(Response.json({ user_id: 'child', role: 'STUDENT' }))
      .mockResolvedValueOnce(Response.json({ display_name: 'Alex', grade_level: '6' }));
    vi.stubGlobal('fetch', fetcher);
    const response = await GET(request(token('child'), token('p')));
    expect(await response.json()).toMatchObject({ student_id: 'child', user: { name: 'Alex', gradeLevel: '6' } });
    expect(fetcher.mock.calls[1][0]).toMatch(/\/students\/child\/profile$/);
    for (const [, init] of fetcher.mock.calls) expect(init.headers.Authorization).toBe('Bearer ' + token('child'));
    expect(response.headers.get('set-cookie')).toBeNull();
  });

  it('keeps the login screen’s learner-only check separate', async () => {
    const fetcher = vi.fn()
      .mockResolvedValueOnce(Response.json({ user_id: 'p' }))
      .mockResolvedValueOnce(Response.json({}, { status: 403 }));
    vi.stubGlobal('fetch', fetcher);
    const response = await GET(request(token('p'), undefined, false));
    expect(response.status).toBe(403);
    expect(response.headers.get('set-cookie')).toBeNull();
  });

  it('distinguishes an outage from an expired session and preserves a valid cookie', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({}, { status: 500 }));
    vi.stubGlobal('fetch', fetcher);
    const response = await GET(request(token('p')));
    expect(response.status).toBe(503);
    expect(response.headers.get('set-cookie')).toBeNull();
    expect((await GET(request())).status).toBe(401);
  });
  it.each([undefined, token('child'), token('other')])('background refresh cannot create or switch accounts (%s)', async cookie => {
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    const response = await GET(request(cookie, token('p'), true, true));
    expect(response.status).toBe(409);
    expect(response.headers.get('set-cookie')).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it('refreshes an existing parent only after verifying the new token', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ user_id: 'p', role: 'PARENT' })));
    const response = await GET(request(token('p', 'old'), token('p'), true, true));
    expect(response.status).toBe(200);
    expect(response.headers.get('set-cookie')).toContain('auth_token=' + token('p'));
  });

  it('never invalidates a valid existing cookie on a failed refresh', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({}, { status: 401 })));
    for (const refresh of [false, true]) {
      const response = await GET(request(token('p', 'old'), token('p'), true, refresh));
      expect(response.status).toBe(401);
      expect(response.headers.get('set-cookie')).toBeNull();
    }
  });

  it('does not treat a network or malformed upstream response as sign-out', async () => {
    for (const fetcher of [vi.fn().mockRejectedValue(new Error('offline')), vi.fn().mockResolvedValue(Response.json({ role: 'PARENT' }))]) {
      vi.stubGlobal('fetch', fetcher);
      const response = await GET(request(token('p')));
      expect(response.status).toBe(503);
      expect(response.headers.get('set-cookie')).toBeNull();
    }
  });
});
