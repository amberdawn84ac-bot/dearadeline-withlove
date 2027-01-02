const RESEND_API_KEY = process.env.RESEND_API_KEY ?? '';
const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? 'https://dearadeline.co';
const FROM_EMAIL = 'Adeline <no-reply@dearadeline.co>';

type FailureCategory =
  | 'configuration'
  | 'transport'
  | 'provider_401'
  | 'provider_403'
  | 'provider_429'
  | 'provider_4xx'
  | 'provider_5xx'
  | 'provider_other_http';

class CoppaEmailFailure extends Error {
  readonly category: FailureCategory;
  readonly status: number | null;

  constructor(category: FailureCategory, status: number | null = null) {
    super('Parental verification email could not be sent.');
    this.category = category;
    this.status = status;
  }
}

function providerFailure(status: number): CoppaEmailFailure {
  if (!Number.isInteger(status) || status < 100 || status > 599) {
    return new CoppaEmailFailure('provider_other_http');
  }
  if (status === 401) return new CoppaEmailFailure('provider_401', status);
  if (status === 403) return new CoppaEmailFailure('provider_403', status);
  if (status === 429) return new CoppaEmailFailure('provider_429', status);
  if (status >= 500) return new CoppaEmailFailure('provider_5xx', status);
  if (status >= 400) return new CoppaEmailFailure('provider_4xx', status);
  return new CoppaEmailFailure('provider_other_http', status);
}

// Operator-only diagnostics: never log an exception, a provider response body,
// recipient, token, key, URL, or account identifier.
export function logCoppaEmailFailure(
  flow: 'onboarding' | 'registration' | 'recovery',
  error: unknown,
): void {
  const known = error instanceof CoppaEmailFailure ? error : null;
  console.error('[consent-email] delivery failed', {
    flow,
    category: known?.category ?? 'unclassified',
    status: known?.status ?? null,
  });
}

function escapeHtml(value: string) {
  return value.replace(/[&<>'"]/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;',
  })[character] ?? character);
}

export function coppaVerificationUrl(token: string) {
  return `${APP_URL}/coppa-verify?token=${encodeURIComponent(token)}`;
}

export async function sendCoppaVerificationEmail(input: {
  parentEmail: string;
  parentName: string;
  studentName: string;
  verifyUrl: string;
}, signal?: AbortSignal): Promise<void> {
  if (!RESEND_API_KEY) throw new CoppaEmailFailure('configuration');
  const parentName = escapeHtml(input.parentName);
  const studentName = escapeHtml(input.studentName);
  const verifyUrl = escapeHtml(input.verifyUrl);
  const html = `
    <div style="font-family:Georgia,serif;max-width:560px;margin:0 auto;color:#2F4731">
      <h2>Hello, ${parentName}</h2>
      <p>${studentName} requested a Dear Adeline learner account. No learning access will be activated until a parent or legal guardian reviews the privacy notice and gives consent.</p>
      <p><a href="${verifyUrl}" style="background:#BD6809;color:#fff;padding:14px 28px;border-radius:8px;text-decoration:none;font-weight:bold;display:inline-block">Review and approve the account</a></p>
      <p style="font-size:13px;color:#666">The link expires in 72 hours. If you did not expect this request, do not approve it.</p>
      <p style="font-size:12px;color:#777">Before approving, read the Children’s Privacy Notice at ${escapeHtml(`${APP_URL}/privacy`)}.</p>
    </div>`;
  let response: Response;
  try {
    response = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      ...(signal ? { signal } : {}),
      headers: { Authorization: `Bearer ${RESEND_API_KEY}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        from: FROM_EMAIL,
        to: [input.parentEmail],
        subject: `Review ${input.studentName}'s Dear Adeline account`,
        html,
      }),
    });
  } catch {
    throw new CoppaEmailFailure('transport');
  }
  if (!response.ok) throw providerFailure(response.status);
}

