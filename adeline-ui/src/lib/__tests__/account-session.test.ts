import { afterEach, describe, expect, it, vi } from 'vitest';
import { accountFetch, setActiveAccount } from '../account-session';
import { clearStudentDataCaches, getSavedTodayPlan, peekLearningPlan } from '../brain-client';
import { scopedBearerToken } from '../account-auth';

const getSession = vi.hoisted(() => vi.fn(async () => ({
  data: { session: { user: { id: 'parent' }, access_token: 'parent-jwt' } },
})));
vi.mock('../supabase', () => ({ supabase: { auth: { getSession } } }));

describe('shared-device account boundary', () => {
  afterEach(() => { setActiveAccount(undefined); clearStudentDataCaches(); vi.unstubAllGlobals(); vi.clearAllMocks(); });
  it('sends the verified child identity without reusing a remembered parent token', async () => {
    setActiveAccount({ id: 'child-a', role: 'STUDENT' });
    expect(await scopedBearerToken()).toBeUndefined();
    expect(getSession).not.toHaveBeenCalled();
    const fetcher = vi.fn(async (_url: RequestInfo | URL, _init?: RequestInit) => Response.json({}));
    vi.stubGlobal('fetch', fetcher);
    await accountFetch('/brain/api/reading-session', { method: 'GET' });
    expect(new Headers(fetcher.mock.calls[0][1]?.headers).get('x-adeline-expected-account')).toBe('child-a');
    expect(fetcher.mock.calls[0][1]?.cache).toBe('no-store');
  });
  it('does not send a request during an unresolved switch', async () => {
    setActiveAccount(null);
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    await expect(accountFetch('/brain/api/onboarding')).rejects.toThrow('being verified');
    expect(fetcher).not.toHaveBeenCalled();
  });
  it('discards a response that finishes after the browser switches learners', async () => {
    setActiveAccount({ id: 'child-a', role: 'STUDENT' });
    let resolve!: (result: Response) => void;
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(r => { resolve = r; })));
    const pending = accountFetch('/brain/api/reading-session');
    setActiveAccount({ id: 'child-b', role: 'STUDENT' });
    resolve(Response.json({ secret: 'child-a private work' }));
    await expect(pending).rejects.toThrow('active account changed');
  });
  it('cannot refill an invalidated saved-plan cache or remove the replacement request', async () => {
    const replies: ((r: Response) => void)[] = [];
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(resolve => replies.push(resolve))));
    const first = getSavedTodayPlan('child-a');
    await vi.waitFor(() => expect(replies).toHaveLength(1));
    const oldResult = expect(first).rejects.toThrow('invalidated');
    clearStudentDataCaches();
    const second = getSavedTodayPlan('child-a');
    await vi.waitFor(() => expect(replies).toHaveLength(2));
    replies[0](Response.json({ marker: 'old' }));
    await oldResult;
    expect(peekLearningPlan('child-a')).toBeNull();
    const joined = getSavedTodayPlan('child-a');
    replies[1](Response.json({ marker: 'new' }));
    expect(await joined).toEqual({ marker: 'new' });
    expect(await second).toEqual({ marker: 'new' });
    expect(peekLearningPlan('child-a')).toEqual({ marker: 'new' });
    expect(replies).toHaveLength(2);
  });
});
