import { NextRequest } from 'next/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { sendCoppaVerificationEmail } from '@/lib/server/coppa-email';
import { POST } from './route';

vi.mock('@/lib/server/coppa-email', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/server/coppa-email')>(),
  coppaVerificationUrl: (token: string) => 'https://dearadeline.co/coppa-verify?token=' + token,
  sendCoppaVerificationEmail: vi.fn(async () => undefined),
}));

const relay = 'test-consent-relay-not-production-0001';
const attackerToken = 'b'.repeat(64);
const under13 = {
  mode: 'register', age_band: 'UNDER_13', display_name: 'Learner',
  username: 'synthetic_child', pin: '1234', parent_name: ' Guardian ',
  parent_email: 'Guardian@EXAMPLE.INVALID', parent_verification_token: attackerToken,
};

function request(body: unknown) {
  return new NextRequest('https://dearadeline.co/api/student-auth', {
    method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' },
  });
}

describe('under-13 signup delivery relay', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.clearAllMocks();
  });

  it('replaces a caller-chosen token and never returns the real token or secret', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', relay);
    const fetcher = vi.fn().mockResolvedValue(Response.json({
      student_id: 'synthetic', requires_parent_verification: true,
    }));
    vi.stubGlobal('fetch', fetcher);
    const response = await POST(request(under13));
    const sent = fetcher.mock.calls[0][1];
    const token = JSON.parse(sent.body).parent_verification_token;
    expect(token).toMatch(/^[a-f0-9]{64}$/);
    expect(token).not.toBe(attackerToken);
    expect(sent.headers['X-Adeline-Consent-Relay']).toBe(relay);
    expect(JSON.parse(sent.body)).toMatchObject({ parent_email: 'guardian@example.invalid', parent_name: 'Guardian' });
    expect(sendCoppaVerificationEmail).toHaveBeenCalledWith({
      parentEmail: 'guardian@example.invalid', parentName: 'Guardian',
      studentName: under13.display_name, verifyUrl: 'https://dearadeline.co/coppa-verify?token=' + token,
    });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true, student_id: 'synthetic', requires_parent_verification: true });
    expect(response.headers.get('set-cookie')).toBeNull();
  });

  it('does not reserve an account without its configured relay secret', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', '');
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    expect((await POST(request(under13))).status).toBe(503);
    expect(fetcher).not.toHaveBeenCalled();
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it('leaves the reserved account pending without a session and logs no provider details', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', relay);
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
      student_id: 'synthetic', requires_parent_verification: true,
    })));
    vi.mocked(sendCoppaVerificationEmail).mockRejectedValueOnce(new Error('private provider details and guardian@example.invalid'));
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    try {
      const response = await POST(request(under13));
      expect(response.status).toBe(502);
      expect(response.headers.get('set-cookie')).toBeNull();
      expect(await response.json()).toEqual({ detail: 'The account was reserved, but the parental verification email could not be sent.' });
      expect(logger.mock.calls).toEqual([['[consent-email] delivery failed', {
        flow: 'registration', category: 'unclassified', status: null,
      }]]);
    } finally {
      logger.mockRestore();
    }
  });

  it('does not leak a generated token in structured upstream validation errors', async () => {
    vi.stubEnv('RESEND_API_KEY', 'unit-test-placeholder');
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', relay);
    vi.stubGlobal('fetch', vi.fn(async (_url: string, options: { body: string }) => Response.json({
      detail: [{ input: JSON.parse(options.body).parent_verification_token }],
    }, { status: 422 })));
    const response = await POST(request(under13));
    expect(response.status).toBe(422);
    expect(await response.json()).toEqual({ detail: 'Learner registration could not be completed.' });
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });

  it('preserves 13-or-older signup without requiring the consent secret', async () => {
    vi.stubEnv('COPPA_BRAIN_RELAY_SECRET', '');
    const fetcher = vi.fn().mockResolvedValue(Response.json({
      token: 'synthetic-session', student_id: 'synthetic', user: { id: 'synthetic' },
    }));
    vi.stubGlobal('fetch', fetcher);
    const response = await POST(request({ ...under13, age_band: '13_OR_OLDER' }));
    expect(response.status).toBe(200);
    expect(fetcher.mock.calls[0][1].headers).not.toHaveProperty('X-Adeline-Consent-Relay');
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).not.toHaveProperty('parent_verification_token');
    expect(sendCoppaVerificationEmail).not.toHaveBeenCalled();
  });
});
