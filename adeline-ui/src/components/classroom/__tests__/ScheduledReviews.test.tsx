import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ScheduledReviews from '../ScheduledReviews';
import { listScheduledReviews, type ScheduledReview } from '@/lib/classroom-client';

vi.mock('@/lib/classroom-client', () => ({ listScheduledReviews: vi.fn() }));
const list = vi.mocked(listScheduledReviews);
const card: ScheduledReview = {
  item_id: 'review-synthetic', title: 'Compare fractions', action: 'retrieve',
  request: { topic: 'Compare fractions', track: 'APPLIED_MATHEMATICS', level: '6', targets: ['exact-skill'], materials: '', action: 'plan' },
};
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe('ScheduledReviews', () => {
  it('links an exact scheduled review rather than implying mastery', async () => {
    list.mockResolvedValue([card, { ...card, item_id: 'review-reteach', title: 'Compare ratios', action: 'reteach' }]);
    render(<ScheduledReviews />);
    expect(await screen.findByRole('link', { name: /Compare fractions/ })).toHaveAttribute('href', '/dashboard/lesson/review-synthetic');
    expect(screen.getByText('Try a different explanation and a fresh task')).toBeTruthy();
  });
  it('retries unavailable data without claiming there are no reviews', async () => {
    list.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([]);
    render(<ScheduledReviews />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Reviews could not be loaded');
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Your learning reviews' })).toBeNull());
    expect(list).toHaveBeenCalledTimes(2);
  });
});
