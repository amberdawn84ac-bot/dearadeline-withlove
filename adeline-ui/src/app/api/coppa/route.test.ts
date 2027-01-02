import { NextRequest } from 'next/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { GET, POST } from './route';

vi.mock('@/lib/server/coppa-email', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/server/coppa-email')>(),
  coppaVerificationUrl: (token: string) => 'https://dearadeline.co/coppa-verify?token=' + token,
  sendCoppaVerificationEmail: vi.fn(async () => undefined),
}));

const token = 'a'.repeat(64);
const approval = { action: 'approve', token, consent: true, privacyNoticeVersion: '2026-08-23' };

function request(body: unknown, authorization?: string) {
  const headers = new Headers({ 'Content-Type': 'application/json' });
  if (authorization) headers.set('Authorization', authorization);
  return new NextRequest('https://dearadeline.co/api/coppa', {
    method: 'POST', body: JSON.stringify(body), headers,
  });
}

describe('parental consent approval', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.clearAllMocks();
  });

  it('never verifies or issues a token in response to GET', async () => {
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    const response = await GET();
    expect(response.status).toBe(405);
    expect(response.headers.get('allow')).toBe('POST');
    expect(response.headers.get('cache-control')).toContain('no-store');
    expect(fetcher).not.toHaveBeenCalled();
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it.each([
    { ...approval, consent: false },
    { ...approval, consent: 'true' },
    { ...approval, privacyNoticeVersion: 'wrong' },
    { ...approval, token: 'bad-token' },
    { token },
  ])('rejects incomplete approval %j without backend access', async body => {
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    expect((await POST(request(body))).status).toBe(422);
    expect(fetcher).not.toHaveBeenCalled();
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it('relays explicit approval and the notice version in a noncached POST', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ ok: true, studentId: 'synthetic' }));
    vi.stubGlobal('fetch', fetcher);
    const response = await POST(request(approval));
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true, studentId: 'synthetic' });
    expect(response.headers.get('cache-control')).toContain('no-store');
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher.mock.calls[0][0]).toMatch(/\/api\/coppa\/verify$/);
    expect(fetcher.mock.calls[0][1]).toMatchObject({
      method: 'POST',
      body: JSON.stringify({ token, consent: true, privacyNoticeVersion: '2026-08-23' }),
      cache: 'no-store',
    });
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it.each([404, 410])('preserves expired or consumed token status (%d)', async status => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({}, { status })));
    expect((await POST(request(approval))).status).toBe(status);
  });

  it('does not report approval after malformed upstream success', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ ok: true })));
    expect((await POST(request(approval))).status).toBe(502);
  });

  it('preserves onboarding issuance, using the saved contact rather than supplied overrides', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', 'test-consent-relay-not-production-0001');
    const fetcher = vi.fn().mockResolvedValue(Response.json({
      ok: true, studentName: 'Stored Learner', parentName: 'Stored Guardian', parentEmail: 'saved@example.invalid',
    }));
    vi.stubGlobal('fetch', fetcher);
    const response = await POST(request({
      studentId: 'synthetic', studentName: 'Learner', parentName: 'Guardian', parentEmail: 'parent@example.invalid',
    }, 'Bearer synthetic'));
    expect(response.status).toBe(200);
    expect(fetcher.mock.calls[0][0]).toMatch(/\/api\/coppa\/token$/);
    expect(fetcher.mock.calls[0][1].headers.Authorization).toBe('Bearer synthetic');
    expect(fetcher.mock.calls[0][1].headers['X-Adeline-Consent-Relay']).toBe('test-consent-relay-not-production-0001');
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).not.toHaveProperty('parentEmail');
    expect(sendCoppaVerificationEmail).toHaveBeenCalledOnce();
    expect(sendCoppaVerificationEmail).toHaveBeenCalledWith({
      studentName: 'Stored Learner', parentName: 'Stored Guardian', parentEmail: 'saved@example.invalid',
      verifyUrl: expect.stringMatching(/coppa-verify\?token=[a-f0-9]{64}$/),
    });
    expect(await response.json()).toEqual({ ok: true, emailSent: true });
  });

  it('fails closed before issuance if the relay credential is missing', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', '');
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    expect((await POST(request({ studentId: 'synthetic' }, 'Bearer synthetic'))).status).toBe(503);
    expect(fetcher).not.toHaveBeenCalled();
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it('logs only a bounded diagnosis and preserves the failed-delivery response', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', 'test-consent-relay-not-production-0001');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
      ok: true, studentName: 'Stored Learner', parentName: 'Stored Guardian', parentEmail: 'saved@example.invalid',
    })));
    vi.mocked(sendCoppaVerificationEmail).mockRejectedValueOnce(new Error('private provider details with saved@example.invalid'));
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    try {
      const response = await POST(request({ studentId: 'synthetic' }, 'Bearer synthetic'));
      expect(response.status).toBe(502);
      expect(await response.json()).toEqual({ error: 'Parental verification email could not be sent.' });
      expect(logger.mock.calls).toEqual([['[consent-email] delivery failed', {
        flow: 'onboarding', category: 'unclassified', status: null,
      }]]);
    } finally {
      logger.mockRestore();
    }
  });

  it('never falls back to a browser address when the saved contact is missing', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', 'test-consent-relay-not-production-0001');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ ok: true })));
    expect((await POST(request({ studentId: 'synthetic', parentEmail: 'untrusted@example.invalid' }, 'Bearer synthetic'))).status).toBe(502);
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });
});


it('preserves legacy cooldown without sending another email or exposing upstream details', async () => {
  vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
  vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', 'test-consent-relay-not-production-0001');
  const fetcher = vi.fn().mockResolvedValue(Response.json({
    detail: 'private backend data',
  }, { status: 429 }));
  vi.stubGlobal('fetch', fetcher);
  try {
    const response = await POST(request({ studentId: 'synthetic' }, 'Bearer synthetic'));
    expect(response.status).toBe(429);
    expect(response.headers.get('retry-after')).toBe('900');
    expect(response.headers.get('cache-control')).toContain('no-store');
    expect(await response.json()).toEqual({ error: 'Please wait 15 minutes before requesting another approval link. A previous link may still be valid.' });
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  } finally {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.clearAllMocks();
  }
});

