import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  getParentAdelineHistory: vi.fn(),
  askParentAdeline: vi.fn(),
}));
vi.mock('@/lib/parent-client', () => mocks);
import { ParentAdelinePanel } from '@/components/parent/ParentAdelinePanel';

const first = {
  id: '10', submission_key: 'saved-first', question: 'What did we learn?',
  answer: 'We investigated estuaries.', created_at: '2026-12-24T00:00:00Z',
};
const pending = {
  id: '11', submission_key: 'saved-pending', question: 'What should we investigate next?',
  answer: null, created_at: '2026-12-24T00:01:00Z',
};

describe('Parent Adeline persisted conversation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.getParentAdelineHistory.mockResolvedValue({ turns: [first, pending], has_more: false });
    mocks.askParentAdeline.mockImplementation(async () => ({ ...pending, answer: 'Try a new sampling comparison.' }));
  });
  it('reloads past and unanswered turns on remount and retries using the original key', async () => {
    const { unmount } = render(<ParentAdelinePanel />);
    expect(await screen.findByText(first.answer)).toBeInTheDocument();
    expect(screen.getByText(pending.question)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry unanswered question' }));
    expect(await screen.findByText('Try a new sampling comparison.')).toBeInTheDocument();
    expect(mocks.askParentAdeline).toHaveBeenCalledWith(pending.question, pending.submission_key);
    expect(screen.getAllByText(pending.question)).toHaveLength(1);
    unmount();
    mocks.getParentAdelineHistory.mockResolvedValue({ turns: [first, { ...pending, answer: 'Try a new sampling comparison.' }], has_more: false });
    render(<ParentAdelinePanel />);
    expect(await screen.findByText('Try a new sampling comparison.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Retry unanswered question' })).not.toBeInTheDocument();
  });
  it('shows an error and retries loading instead of falsely displaying an empty conversation', async () => {
    mocks.getParentAdelineHistory.mockRejectedValueOnce(new Error('Could not load your saved conversation.'));
    render(<ParentAdelinePanel />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load your saved conversation.');
    expect(screen.getByRole('button', { name: 'Send question' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(screen.getByText(first.answer)).toBeInTheDocument());
  });
});
