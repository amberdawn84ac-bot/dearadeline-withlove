import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { StudentProvider } from '@/lib/useStudent';
import { AppSidebar } from '@/components/nav/AppSidebar';
import Today from '../page';
import ParentHome from '../parent/page';
import Explore from '../explore/page';
import Spaces from '../spaces/page';

const mocks = vi.hoisted(() => ({
  family: vi.fn(), list: vi.fn(), redirect: vi.fn(), session: vi.fn(),
  subscribe: vi.fn(), unsubscribe: vi.fn(),
  path: '/dashboard/explore',
}));
vi.mock('next/navigation', () => ({
  useRouter: () => ({}), usePathname: () => mocks.path,
  redirect: mocks.redirect,
}));
vi.mock('@/lib/supabase', () => ({ supabase: { auth: { getSession: mocks.session, onAuthStateChange: mocks.subscribe } } }));
vi.mock('@/lib/parent-client', () => ({ getFamilyDashboard: mocks.family }));
vi.mock('@/lib/brain-client', () => ({ clearStudentDataCaches: vi.fn() }));
vi.mock('@/lib/classroom-client', () => ({
  ESTUARY_ITEM: 'sample', TRACKS: { CREATION_SCIENCE: 'Science' },
  listClassrooms: mocks.list, listUnitMaps: async () => [],
}));
vi.mock('@/components/AdelineConversationCard', () => ({ AdelineConversationCard: () => <div>Learner chat</div> }));
vi.mock('@/components/classroom/StudyGroup', () => ({ default: () => <div>Learner group</div> }));

const parent = { ok: true, parent: { id: 'p1', name: 'Pat' } };
function network(identity: unknown = parent, status = 200) {
  const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/student-auth?dashboard=1&refresh=1') return Response.json(parent);
    if (url === '/api/student-auth?dashboard=1') return Response.json(identity, { status });
    if (url.startsWith('/brain/daily-bread')) return Response.json({});
    if (url === '/brain/auth/dashboard') return Response.json({ role: 'PARENT', user_id: 'p1' });
    if (url === '/brain/unit-maps') return Response.json([{ item: 'unit-1', topic: 'Energy' }]);
    if (url === '/brain/unit-maps/family/children') return Response.json([{ grade: '1' }, { grade: '6' }, { grade: '11' }]);
    if (url === '/brain/unit-maps/adaptive/progress') return Response.json({ skills: [], next: [], courses: [], credits: 0 });
    throw new Error('Unexpected request ' + url + ' ' + options?.method);
  });
  vi.stubGlobal('fetch', fetcher);
  return fetcher;
}

describe('parent dashboard navigation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.list.mockResolvedValue([]);
    mocks.subscribe.mockReturnValue({ data: { subscription: { unsubscribe: mocks.unsubscribe } } });
    mocks.path = '/dashboard/explore';
    mocks.session.mockResolvedValue({ data: { session: { access_token: 'test-parent', user: { id: 'p1' } } } });
  });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('opens the family planner directly and sends Today and the logo to parent home', async () => {
    const requests = network();
    render(<StudentProvider><AppSidebar><Explore /></AppSidebar></StudentProvider>);
    expect(await screen.findByRole('heading', { name: 'Explore as a family' })).toBeInTheDocument();
    expect(await screen.findByDisplayValue('1, 6, 11')).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Energy' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Explore' })).toHaveAttribute('aria-current', 'page');
    for (const name of ['Today', 'Dear Adeline']) {
      expect(screen.getByRole('link', { name })).toHaveAttribute('href', '/dashboard/parent');
    }
    fireEvent.click(screen.getByRole('button', { name: 'Parent profile' }));
    expect(screen.getByText('Pat · Parent')).toBeInTheDocument();
    expect(screen.queryByText(/please sign in/i)).not.toBeInTheDocument();
    expect(mocks.list).not.toHaveBeenCalled();
    const calls = requests.mock.calls.filter(([url]) => url.startsWith('/brain/unit-maps'));
    expect(calls).toHaveLength(2);
    for (const [, init] of calls) expect(new Headers(init?.headers).get('authorization')).toBe('Bearer test-parent');
  });

  it('handles old Today bookmarks without starting learner requests', async () => {
    network();
    render(<StudentProvider><Today /></StudentProvider>);
    await waitFor(() => expect(mocks.redirect).toHaveBeenCalledWith('/dashboard/parent'));
    expect(mocks.list).not.toHaveBeenCalled();
    expect(screen.queryByText('Learner chat')).toBeNull();
  });

  it('opens the parent Today destination for a family with no learners', async () => {
    network();
    mocks.family.mockResolvedValue({ parent_id: 'p1', students: [] });
    render(<StudentProvider><ParentHome /></StudentProvider>);
    expect(await screen.findByText('Add your first learner')).toBeInTheDocument();
    expect(mocks.family).toHaveBeenCalledTimes(1);
    expect(mocks.list).not.toHaveBeenCalled();
  });

  it('does not show data returned for a different parent after a switch', async () => {
    network();
    mocks.family.mockResolvedValue({ parent_id: 'another', students: [] });
    render(<StudentProvider><ParentHome /></StudentProvider>);
    expect(await screen.findByText(/Your account changed/)).toBeInTheDocument();
    expect(screen.queryByText('Add your first learner')).toBeNull();
  });

  it('never queries the parent dashboard from a learner bookmark', async () => {
    network({ student_id: 'child', user: { name: 'Alex', gradeLevel: '6' } });
    render(<StudentProvider><ParentHome /></StudentProvider>);
    expect(await screen.findByRole('link', { name: 'Back to Today' })).toHaveAttribute('href', '/dashboard');
    expect(mocks.family).not.toHaveBeenCalled();
  });

  it('supports a verified cookie-only parent on the original Spaces URL', async () => {
    mocks.session.mockResolvedValue({ data: { session: null } });
    network();
    render(<StudentProvider><Spaces /></StudentProvider>);
    expect(await screen.findByRole('button', { name: 'Energy' })).toBeEnabled();
    expect(mocks.list).not.toHaveBeenCalled();
  });

  it('shows a recoverable outage instead of sending the family to sign in', async () => {
    const fetcher = network();
    fetcher.mockResolvedValueOnce(Response.json({}, { status: 503 }));
    render(<StudentProvider><Explore /></StudentProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    expect(await screen.findByDisplayValue('1, 6, 11')).toBeInTheDocument();
  });

  it('offers both sign-in paths for an expired session', async () => {
    network({}, 401);
    render(<StudentProvider><Explore /></StudentProvider>);
    expect(await screen.findByRole('link', { name: 'Parent sign-in' })).toHaveAttribute('href', '/login?parent=1');
    expect(screen.getByRole('link', { name: 'Learner sign-in' })).toHaveAttribute('href', '/login');
    expect(mocks.list).not.toHaveBeenCalled();
  });

  it('renews only the currently open parent session without reloading the planner', async () => {
    const requests = network();
    const view = render(<StudentProvider><Explore /></StudentProvider>);
    expect(await screen.findByDisplayValue('1, 6, 11')).toBeInTheDocument();
    const callback = mocks.subscribe.mock.calls[0][0];
    callback('TOKEN_REFRESHED', { user: { id: 'another' }, access_token: 'other-token' });
    expect(requests.mock.calls.some(([url]) => url.includes('refresh=1'))).toBe(false);
    callback('TOKEN_REFRESHED', { user: { id: 'p1' }, access_token: 'renewed-token' });
    await waitFor(() => expect(requests).toHaveBeenCalledWith('/api/student-auth?dashboard=1&refresh=1', expect.objectContaining({
      headers: { Authorization: 'Bearer renewed-token' },
    })));
    expect(screen.getByDisplayValue('1, 6, 11')).toBeInTheDocument();
    expect(requests.mock.calls.filter(([url]) => url === '/api/student-auth?dashboard=1')).toHaveLength(1);
    view.unmount();
    expect(mocks.unsubscribe).toHaveBeenCalled();
  });

  it('keeps learner Today and Explore separate from family planning', async () => {
    const requests = network({ student_id: 'child', user: { name: 'Alex', gradeLevel: '6' } });
    render(<StudentProvider><AppSidebar><Explore /></AppSidebar></StudentProvider>);
    expect(await screen.findByRole('heading', { name: 'Your explorations' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Today' })).toHaveAttribute('href', '/dashboard');
    await waitFor(() => expect(mocks.list).toHaveBeenCalledWith('child'));
    expect(screen.queryByText('Family units and assignments')).toBeNull();
    expect(requests.mock.calls.some(([url]) => url.includes('/family/children'))).toBe(false);
  });
});
