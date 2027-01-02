import { afterEach, describe, expect, it, vi } from 'vitest';

const input = {
  parentEmail: 'synthetic-guardian@example.invalid',
  parentName: 'Synthetic & Guardian',
  studentName: 'Synthetic <Learner>',
  verifyUrl: 'https://dearadeline.co/coppa-verify?token=synthetic-token',
};

async function loadHelper(key = 'unit-test-key') {
  vi.resetModules();
  vi.stubEnv('RESEND_API_KEY', key);
  vi.stubEnv('NEXT_PUBLIC_APP_URL', 'https://dearadeline.co');
  return import('./coppa-email');
}

describe('consent email provider diagnostics', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
    vi.resetModules();
  });

  it.each([
    { status: 401, category: 'provider_401' },
    { status: 403, category: 'provider_403' },
    { status: 429, category: 'provider_429' },
    { status: 422, category: 'provider_4xx' },
    { status: 503, category: 'provider_5xx' },
    { status: 302, category: 'provider_other_http' },
  ])('reports only a bounded diagnosis for HTTP $status', async ({ status, category }) => {
    const helper = await loadHelper();
    const providerResponse = new Response('private body: synthetic-guardian@example.invalid synthetic-token unit-test-key', {
      status,
      statusText: 'private provider status text',
    });
    const fetcher = vi.fn().mockResolvedValue(providerResponse);
    vi.stubGlobal('fetch', fetcher);
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const failure: unknown = await helper.sendCoppaVerificationEmail(input).then(
      () => undefined, (error: unknown) => error,
    );
    expect(failure).toBeInstanceOf(Error);
    helper.logCoppaEmailFailure('registration', failure);
    expect(logger.mock.calls).toEqual([['[consent-email] delivery failed', {
      flow: 'registration', category, status,
    }]]);
    expect(providerResponse.bodyUsed).toBe(false);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it('sanitizes network or aborted transport exceptions', async () => {
    const helper = await loadHelper();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('private transport message synthetic-token')));
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const failure: unknown = await helper.sendCoppaVerificationEmail(input).then(
      () => undefined, (error: unknown) => error,
    );
    expect(failure).toBeInstanceOf(Error);
    helper.logCoppaEmailFailure('recovery', failure);
    expect(logger.mock.calls).toEqual([['[consent-email] delivery failed', {
      flow: 'recovery', category: 'transport', status: null,
    }]]);
  });

  it('reports missing configuration without making a request', async () => {
    const helper = await loadHelper('');
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const failure: unknown = await helper.sendCoppaVerificationEmail(input).then(
      () => undefined, (error: unknown) => error,
    );
    expect(failure).toBeInstanceOf(Error);
    helper.logCoppaEmailFailure('onboarding', failure);
    expect(logger.mock.calls).toEqual([['[consent-email] delivery failed', {
      flow: 'onboarding', category: 'configuration', status: null,
    }]]);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it('bounds unknown status values and never inspects unknown error properties', async () => {
    const helper = await loadHelper();
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 700 }));
    const failure: unknown = await helper.sendCoppaVerificationEmail(input).then(
      () => undefined, (error: unknown) => error,
    );
    expect(failure).toBeInstanceOf(Error);
    helper.logCoppaEmailFailure('onboarding', failure);
    helper.logCoppaEmailFailure('onboarding', { category: 'private-body', status: 'synthetic-token' });
    expect(logger.mock.calls).toEqual([
      ['[consent-email] delivery failed', { flow: 'onboarding', category: 'provider_other_http', status: null }],
      ['[consent-email] delivery failed', { flow: 'onboarding', category: 'unclassified', status: null }],
    ]);
  });

  it('keeps the successful send payload, recipient and caller signal unchanged', async () => {
    const helper = await loadHelper();
    const fetcher = vi.fn().mockResolvedValue(Response.json({ id: 'synthetic' }));
    vi.stubGlobal('fetch', fetcher);
    const logger = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const signal = new AbortController().signal;
    await expect(helper.sendCoppaVerificationEmail(input, signal)).resolves.toBeUndefined();
    expect(fetcher).toHaveBeenCalledOnce();
    const [url, options] = fetcher.mock.calls[0];
    expect(url).toBe('https://api.resend.com/emails');
    expect(options).toMatchObject({
      method: 'POST', signal,
      headers: { Authorization: 'Bearer unit-test-key', 'Content-Type': 'application/json' },
    });
    expect(JSON.parse(options.body)).toMatchObject({
      from: 'Adeline <no-reply@dearadeline.co>',
      to: [input.parentEmail],
      subject: "Review Synthetic <Learner>'s Dear Adeline account",
      html: expect.stringContaining('Synthetic &lt;Learner&gt;'),
    });
    expect(JSON.parse(options.body).html).toContain('Synthetic &amp; Guardian');
    expect(JSON.parse(options.body).html).toContain(input.verifyUrl);
    expect(helper.coppaVerificationUrl('synthetic token')).toBe('https://dearadeline.co/coppa-verify?token=synthetic%20token');
    expect(logger).not.toHaveBeenCalled();
  });
});
