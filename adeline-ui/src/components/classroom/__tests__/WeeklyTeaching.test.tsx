import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import WeeklyTeaching from '../WeeklyTeaching';
import { unitApi } from '../UnitBuilder';

vi.mock('../UnitBuilder', () => ({
  unitApi: vi.fn(),
  default: ({ item }: { item: string }) => <div>Teaching pack: {item}</div>,
}));
vi.mock('@/lib/classroom-client', () => ({
  TRACKS: { CREATION_SCIENCE: 'Creation and science', TRUTH_HISTORY: 'History' },
}));
const source = { key: 'energy', title: 'Energy at home', topic: 'Energy', track: 'CREATION_SCIENCE' };
const learner = {
  name: 'Learner A', grade: '10', records_available: true, approved_credits: 3,
  next: [{ id: 'a', title: 'Heat transfer', status: 'developing' }, { id: 'b', title: 'Energy', status: 'mastered', due: true }, { id: 'c', title: 'Circuits', status: 'ready' }],
  courses: [{ title: 'Physics', ready: false, missing: ['a'] }, { title: 'English', ready: true, missing: [] }],
  plan_date: '2026-12-29', credit_gaps: [{ bucket: 'Science', remaining: 2 }], saved_priorities: [{ title: 'Writing', track: 'ELA' }],
};
const snapshot = {
  week: '2026-12-27', enabled: false, stamp: 'new', source,
  students: [learner, { ...learner, name: 'Learner B', grade: '6', next: [], courses: [], credit_gaps: [], saved_priorities: [] }],
  saved: [{ item: 'old', topic: 'Light and heat', weekly: { stamp: 'old', source: 'energy', parent_choice: false } }],
};
const api = vi.mocked(unitApi);
function mockContext(data = snapshot) {
  api.mockImplementation(async (path) => {
    if (path === '/weekly/context') return data as never;
    if (path === '/weekly/prepare') return { item: 'new', unit: {} } as never;
    if (path === '/old') return {} as never;
    return undefined as never;
  });
}
beforeEach(() => { api.mockReset(); });
describe('parent weekly teaching', () => {
  it('reads verified priorities, flags a stale pack, and changes only the opt-in preference', async () => {
    mockContext();
    render(<WeeklyTeaching />);
    expect(await screen.findByText(/Current family investigation: Energy at home/)).toBeInTheDocument();
    expect(screen.getByText('Reteach: Heat transfer')).toBeInTheDocument();
    expect(screen.getByText('Review: Energy')).toBeInTheDocument();
    expect(screen.getByText('Check readiness: Circuits')).toBeInTheDocument();
    expect(screen.getByText(/Physics · 1 missing course skills/)).toBeInTheDocument();
    expect(screen.getByText(/English · Ready for parent review/)).toBeInTheDocument();
    expect(screen.getByText(/Science 2 remaining/)).toBeInTheDocument();
    expect(screen.getByText(/Saved plan topics: Writing/)).toBeInTheDocument();
    expect(screen.getByText(/No verified next skill/)).toBeInTheDocument();
    expect(screen.getByText(/Learning context changed/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox'));
    await waitFor(() => expect(screen.getByRole('checkbox')).toBeChecked());
    expect(api).toHaveBeenCalledWith('/weekly/settings', { enabled: true }, 'PUT', true);
    expect(api).not.toHaveBeenCalledWith('/weekly/prepare', expect.anything(), expect.anything(), expect.anything());
    fireEvent.click(screen.getByRole('button', { name: 'Refresh learning priorities' }));
    await waitFor(() => expect(api.mock.calls.filter(c => c[0] === '/weekly/context')).toHaveLength(2));
  });
  it('opens saved lessons and creates a new revised pack with a parent-selected direction', async () => {
    mockContext();
    const { rerender } = render(<WeeklyTeaching />);
    fireEvent.click(await screen.findByRole('button', { name: 'Open prepared lessons' }));
    expect(await screen.findByText('Teaching pack: old')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Back to weekly plans' }));
    rerender(<WeeklyTeaching suggestedDirection={{ text: 'River history', revision: 1 }} />);
    const direction = screen.getByRole('textbox', { name: /Optional change of direction/ });
    expect(direction).toHaveValue('River history');
    fireEvent.change(direction, { target: { value: 'Local river history' } });
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'TRUTH_HISTORY' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create revised draft' }));
    expect(await screen.findByText('Teaching pack: new')).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith('/weekly/prepare', { direction: 'Local river history', track: 'TRUTH_HISTORY', revise: true }, 'POST', true);
  });
  it('does not invent progress or allow preparation with a missing working grade', async () => {
    const missing = { ...learner, grade: null, records_available: false, plan_date: null, approved_credits: null };
    api.mockResolvedValue({ ...snapshot, source: null, students: [missing], saved: [] } as never);
    render(<WeeklyTeaching />);
    expect(await screen.findByText(/No active family investigation/)).toBeInTheDocument();
    expect(screen.getByText(/Records unavailable/)).toBeInTheDocument();
    expect(screen.getByText(/Working grade unknown/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Prepare this week' })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Open energy/ })).toBeDisabled();
  });
  it('recovers from context and pack failures, then opens the reference investigation', async () => {
    api.mockRejectedValueOnce(new Error('Offline'));
    render(<WeeklyTeaching />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Offline');
    mockContext();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh learning priorities' }));
    await screen.findByText(/Current family investigation/);
    api.mockResolvedValueOnce(null as never);
    fireEvent.click(screen.getByRole('button', { name: 'Open prepared lessons' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This pack is no longer available.');
    api.mockRejectedValueOnce('unexpected');
    fireEvent.click(screen.getByRole('button', { name: 'Prepare this week' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Saved work is unchanged');
    fireEvent.click(screen.getByRole('button', { name: /Open energy/ }));
    expect(await screen.findByText('Teaching pack: new')).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith('/weekly/prepare', { direction: 'Energy, heat & survival', track: 'CREATION_SCIENCE', revise: false }, 'POST', true);
  });
});
