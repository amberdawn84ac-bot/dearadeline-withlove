import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import CoppaPendingPage from './page';

const mock = vi.hoisted(() => ({ getSession: vi.fn() }));
vi.mock('@/lib/supabase', () => ({ supabase: { auth: { getSession: mock.getSession } } }));

describe('pending approval recovery', () => {
  afterEach(() => {
    cleanup();
    mock.getSession.mockReset();
    vi.unstubAllGlobals();
  });

  it('does not automatically send a legacy link and uses only the explicit active email session', async () => {
    mock.getSession.mockResolvedValue({
      data: { session: { user: { id: 'synthetic' }, access_token: 'synthetic-session' } }, error: null,
    });
    const fetcher = vi.fn().mockResolvedValue(Response.json({ ok: true, emailSent: true }));
    vi.stubGlobal('fetch', fetcher);
    render(<CoppaPendingPage />);
    expect(fetcher).not.toHaveBeenCalled();
    expect(mock.getSession).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Request using your email sign-in' }));
    expect(await screen.findByRole('status')).toHaveTextContent('An approval link was sent');
    expect(fetcher).toHaveBeenCalledWith('/api/coppa', {
      method: 'POST',
      headers: { Authorization: 'Bearer synthetic-session', 'Content-Type': 'application/json' },
      body: JSON.stringify({ studentId: 'synthetic' }),
      cache: 'no-store',
    });
  });

  it('preserves a useful cooldown message and does not assert delivery on 429', async () => {
    mock.getSession.mockResolvedValue({
      data: { session: { user: { id: 'synthetic' }, access_token: 'synthetic-session' } }, error: null,
    });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({}, { status: 429 })));
    render(<CoppaPendingPage />);
    fireEvent.click(screen.getByRole('button', { name: 'Request using your email sign-in' }));
    const status = await screen.findByRole('status');
    expect(status).toHaveTextContent('Please wait 15 minutes');
    expect(status).not.toHaveTextContent('An approval link was sent');
  });

  it('requires a signed-in legacy session and keeps learner PIN recovery available', async () => {
    mock.getSession.mockResolvedValue({ data: { session: null }, error: null });
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    render(<CoppaPendingPage />);
    fireEvent.click(screen.getByRole('button', { name: 'Request using your email sign-in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No active email sign-in');
    expect(fetcher).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Learner name')).toBeInTheDocument();
    expect(screen.getByLabelText('4-digit PIN')).toBeInTheDocument();
  });
});
