'use client';

// The browser's verified dashboard identity is a consistency guard, not an
// authentication credential. The server still verifies the signed cookie.
export type ActiveAccount = { id: string; role: 'PARENT' | 'STUDENT' };
export const EXPECTED_ACCOUNT_HEADER = 'x-adeline-expected-account';
export const ACCOUNT_CHANGE_KEY = 'adeline-account-change-v1';
let account: ActiveAccount | null | undefined;
let generation = 0;

export function setActiveAccount(next: ActiveAccount | null | undefined) {
  if (account === next || (account && next && account.id === next.id && account.role === next.role)) return;
  account = next;
  generation++;
}
export function getActiveAccount() { return account; }
export function accountGeneration() { return generation; }

function scopedRequest(input: RequestInfo | URL): boolean {
  const raw = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
  try {
    const base = typeof window === 'undefined' ? 'http://localhost' : window.location.origin;
    const url = new URL(raw, base);
    return url.origin === base && (url.pathname.startsWith('/brain/') ||
      /^\/api\/(?:reader-chat|spaces|students|genui|student-auth|reading-books)(?:\/|$)/.test(url.pathname));
  } catch { return false; }
}

export async function accountFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  if (!scopedRequest(input) || account === undefined) return fetch(input, init);
  if (!account) throw new Error('Your account is being verified. Please wait.');
  const started = generation;
  const headers = new Headers(input instanceof Request ? input.headers : undefined);
  new Headers(init?.headers).forEach((value, name) => headers.set(name, value));
  headers.set(EXPECTED_ACCOUNT_HEADER, account.id);
  const response = await fetch(input, { ...init, headers, cache: 'no-store' });
  if (started !== generation) throw new Error('Your active account changed. Reopen the dashboard.');
  return response;
}

// No names, IDs, or tokens are written to browser storage. Only a change
// signal is shared between tabs; each tab resolves the real cookie itself.
export function publishAccountChange() {
  try { localStorage.setItem(ACCOUNT_CHANGE_KEY, Date.now() + ':' + Math.random()); } catch { /* storage disabled */ }
}

let authTail: Promise<unknown> = Promise.resolve();
export async function withAuthSessionLock<T>(task: () => Promise<T>): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.locks) {
    return await navigator.locks.request('dear-adeline-session-cookie', task);
  }
  // Older browsers still serialize in this tab. Expected-account checks
  // remain necessary across tabs and on interrupted requests.
  const result = authTail.then(task, task);
  authTail = result.catch(() => undefined);
  return result;
}
