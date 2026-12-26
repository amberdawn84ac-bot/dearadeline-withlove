import { render, screen, fireEvent } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { AccountBoundary } from './AccountBoundary';

const identity = vi.hoisted(() => ({ current: { parent: null, student: null, loading: true, checking: false, sessionError: false, refresh: vi.fn() } as Record<string, unknown> }));
vi.mock('@/lib/useStudent', () => ({ useStudent: () => identity.current }));
vi.mock('./AppSidebar', () => ({ AppSidebar: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

function PrivateDraft() {
  const [draft, setDraft] = useState('');
  return <input aria-label="Private draft" value={draft} onChange={e => setDraft(e.target.value)} />;
}

describe('private dashboard mounting', () => {
  it('does not mount unverified data and remounts every account-local component on a switch', () => {
    const view = render(<AccountBoundary><PrivateDraft /></AccountBoundary>);
    expect(screen.queryByLabelText('Private draft')).toBeNull();
    identity.current = { ...identity.current, loading: false, student: { id: 'a' } };
    view.rerender(<AccountBoundary><PrivateDraft /></AccountBoundary>);
    fireEvent.change(screen.getByLabelText('Private draft'), { target: { value: 'private work' } });
    identity.current = { ...identity.current, checking: true };
    view.rerender(<AccountBoundary><PrivateDraft /></AccountBoundary>);
    expect(screen.getByLabelText('Private draft')).not.toBeVisible();
    identity.current = { ...identity.current, checking: false };
    view.rerender(<AccountBoundary><PrivateDraft /></AccountBoundary>);
    expect(screen.getByLabelText('Private draft')).toHaveValue('private work');
    identity.current = { ...identity.current, student: { id: 'b' } };
    view.rerender(<AccountBoundary><PrivateDraft /></AccountBoundary>);
    expect(screen.getByLabelText('Private draft')).toHaveValue('');
  });
});
