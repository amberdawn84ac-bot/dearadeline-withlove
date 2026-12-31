import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { reapproveLinkedStudent } from '@/lib/parent-client';
import { PendingLearnerApproval } from '../PendingLearnerApproval';

vi.mock('@/lib/parent-client', () => ({ reapproveLinkedStudent: vi.fn() }));

describe('PendingLearnerApproval', () => {
  beforeEach(() => {
    vi.mocked(reapproveLinkedStudent).mockReset();
  });

  it('requires explicit current notice consent before approving an existing learner', async () => {
    vi.mocked(reapproveLinkedStudent).mockResolvedValue(undefined);
    const refresh = vi.fn();
    render(<PendingLearnerApproval studentId="synthetic-child" studentName="Synthetic learner" onApproved={refresh} />);
    const button = screen.getByRole('button', { name: /approve existing learner/i });
    expect(button).toBeDisabled();
    expect(screen.getByRole('link', { name: /privacy notice/i })).toHaveAttribute('href', '/privacy');
    fireEvent.click(button);
    expect(reapproveLinkedStudent).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('checkbox'));
    expect(button).not.toBeDisabled();
    fireEvent.click(button);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(reapproveLinkedStudent).toHaveBeenCalledTimes(1);
    expect(reapproveLinkedStudent).toHaveBeenCalledWith('synthetic-child', true);
  });

  it('keeps the recovery action available on failure and never claims success', async () => {
    vi.mocked(reapproveLinkedStudent).mockRejectedValue(new Error('synthetic error'));
    const refresh = vi.fn();
    render(<PendingLearnerApproval studentId="synthetic-child" studentName="Synthetic learner" onApproved={refresh} />);
    fireEvent.click(screen.getByRole('checkbox'));
    const button = screen.getByRole('button', { name: /approve existing learner/i });
    fireEvent.click(button);
    expect(await screen.findByRole('alert')).toHaveTextContent('Please try again');
    expect(button).not.toBeDisabled();
    expect(refresh).not.toHaveBeenCalled();
  });
});
