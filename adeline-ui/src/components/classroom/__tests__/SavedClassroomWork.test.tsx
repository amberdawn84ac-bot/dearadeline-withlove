import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { listSavedClassroomWork } from '@/lib/classroom-client';
import SavedClassroomWork from '../SavedClassroomWork';

vi.mock('@/lib/classroom-client', () => ({ listSavedClassroomWork: vi.fn() }));

it('shows saved work separately from reviewed work and gives learners a scene link', async () => {
  vi.mocked(listSavedClassroomWork).mockResolvedValue([
    { id: 'a', item_id: 'river', scene_id: 'predict', title: 'River prediction', saved_at: '2026-08-12', text: 'I drew layers.', review_status: null, review_message: null, next_steps: [] },
    { id: 'b', item_id: 'river', scene_id: 'explain', title: 'River explanation', saved_at: '2026-08-13', text: 'Salt water is denser.', review_status: 'reviewed', review_message: 'Explained density.', next_steps: ['Compare a different example.'] },
  ]);
  render(<SavedClassroomWork studentId="learner-one" />);
  expect(await screen.findByText('Saved for review')).toBeInTheDocument();
  expect(screen.getByText('Reviewed')).toBeInTheDocument();
  expect(screen.getByText(/credits earned are tracked separately/i)).toBeInTheDocument();
  expect(screen.getByText('Open this part of the lesson', { selector: 'a[href$="?scene=predict"]' })).toHaveAttribute('href', '/dashboard/lesson/river?scene=predict');
  expect(listSavedClassroomWork).toHaveBeenCalledWith('learner-one');
});

it('reports a failed load and lets a learner try again', async () => {
  vi.mocked(listSavedClassroomWork).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([]);
  render(<SavedClassroomWork studentId="learner-two" />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Saved work couldn’t be loaded.');
  screen.getByRole('button', { name: 'Try again' }).click();
  expect(await screen.findByText('No classroom responses have been saved yet.')).toBeInTheDocument();
});
