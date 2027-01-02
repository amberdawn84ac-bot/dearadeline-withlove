import { NextRequest } from 'next/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { POST } from './route';

const queued = vi.hoisted(() => [] as Array<() => Promise<void>>);
vi.mock('next/server', async (importOriginal) => ({
  ...await importOriginal<typeof import('next/server')>(),
  after: (work: () => Promise<void>) => { queued.push(work); },
}));
vi.mock('@/lib/server/coppa-email', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/server/coppa-email')>(),
  coppaVerificationUrl: (token: string) => 'https://dearadeline.co/coppa-verify?token=' + token,
  sendCoppaVerificationEmail: vi.fn(async () => undefined),
}));

const RELAY = 'test-consent-relay-not-production-0001';
const browserPayload = {
  username: 'Learner_1', pin: '1234',
  parent_email: 'attacker@example.invalid',
  parent_name: 'Attacker', parent_verification_token: 'b'.repeat(64),
};
const delivery = { parent_email: 'guardian@example.invalid', parent_name: 'Guardian', student_name: 'Learner' };

function request(body: unknown = browserPayload) {
  return new NextRequest('https://dearadeline.co/api/student-auth/resend-consent', {
    method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' },
  });
}

function configure() {
  vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
  vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', RELAY);
}

describe('pending consent recovery', () => {
  afterEach(() => {
    queued.length = 0;
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.clearAllMocks();
  });

  it('acknowledges before any account-dependent work and delivers only to the persisted contact', async () => {
    configure();
    const fetcher = vi.fn().mockResolvedValue(Response.json({ delivery }));
    vi.stubGlobal('fetch', fetcher);
    const response = await POST(request());
    expect(fetcher).not.toHaveBeenCalled();
    expect(response.status).toBe(202);
    expect(response.headers.get('cache-control')).toContain('no-store');
    expect(response.headers.get('set-cookie')).toBeNull();
    expect(queued).toHaveLength(1);
    const body = await response.text();
    expect(body).not.toContain(delivery.parent_email);
    expect(body).not.toContain(RELAY);
    await queued[0]();
    const options = fetcher.mock.calls[0][1];
    const token = JSON.parse(options.body).parent_verification_token;
    expect(token).toMatch(/^[a-f0-9]{64}$/);
    expect(token).not.toBe(browserPayload.parent_verification_token);
    expect(body).not.toContain(token);
    expect(options.headers['X-Adeline-Consent-Relay']).toBe(RELAY);
    expect(options.redirect).toBe('error');
    expect(JSON.parse(options.body)).toEqual({ username: 'learner_1', pin: '1234', parent_verification_token: token });
    expect(sendCoppaVerificationEmail).toHaveBeenCalledWith({
      parentEmail: delivery.parent_email, parentName: delivery.parent_name,
      studentName: delivery.student_name, verifyUrl: 'https://dearadeline.co/coppa-verify?token=' + token,
    }, expect.any(AbortSignal));
  });

  it.each([200, 403, 429, 500])('does not send or disclose account data for status %s without delivery', async (status) => {
    configure();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ delivery: null }, { status })));
    const response = await POST(request());
    expect(response.status).toBe(202);
    expect(await response.json()).toEqual({
      message: 'If a pending account matches, a new approval link can be sent to its saved guardian email. Check the inbox and spam folder, and allow 15 minutes before trying again.',
    });
    await queued[0]();
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it('does not expose provider failure or create a session', async () => {
    configure();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ delivery })));
    vi.mocked(sendCoppaVerificationEmail).mockRejectedValueOnce(new Error('private provider details'));
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    try {
      const response = await POST(request());
      expect(logger).not.toHaveBeenCalled();
      await expect(queued[0]()).resolves.toBeUndefined();
      expect(response.status).toBe(202);
      expect(response.headers.get('set-cookie')).toBeNull();
      expect(await response.json()).toEqual({
        message: 'If a pending account matches, a new approval link can be sent to its saved guardian email. Check the inbox and spam folder, and allow 15 minutes before trying again.',
      });
      expect(logger.mock.calls).toEqual([['[consent-email] delivery failed', {
        flow: 'recovery', category: 'unclassified', status: null,
      }]]);
    } finally {
      logger.mockRestore();
    }
  });

  it('does not queue work with missing relay configuration or invalid credentials', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', '');
    expect((await POST(request())).status).toBe(503);
    configure();
    expect((await POST(request({ username: 'x', pin: '12345' }))).status).toBe(400);
    expect(queued).toHaveLength(0);
  });
});

