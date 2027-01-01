import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DailyBreadLessonPage from '../page';

const state = vi.hoisted(() => ({
  account: {} as { parent: { id: string } | null; student: { id: string; gradeLevel: string } | null },
  request: vi.fn(),
}));
vi.mock('@/lib/useStudent', () => ({ useStudent: () => state.account }));
vi.mock('@/lib/account-session', () => ({ accountFetch: state.request }));

const passage = {
  reference: 'Synthetic source reference',
  lessonTitle: 'Family reading fixture',
  verse: 'Synthetic close rendering',
  originalText: 'Synthetic source characters',
  translationLabel: 'Close rendering from a synthetic source',
  original: 'Synthetic key word',
  originalMeaning: 'Synthetic meaning',
  context: 'Synthetic context',
  bigIdea: 'Synthetic idea',
  readTogether: ['Read the surrounding text'],
  familyDiscussion: ['Discuss together'],
  creditConnections: ['DISCIPLESHIP'],
  portfolioEvidence: ['Record a reflection'],
};
const study = {
  is_fox: false,
  sections: [{ heading: 'Reviewed fixture section', content: 'Synthetic study content.' }],
};
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe('Daily Bread family access', () => {
  it('opens a parent reading without a learner or automatic provider request; family study is explicit', async () => {
    state.account = { parent: { id: 'parent' }, student: null };
    state.request.mockResolvedValueOnce(Response.json(passage)).mockResolvedValueOnce(Response.json(study));
    render(<DailyBreadLessonPage />);
    expect(await screen.findByRole('heading', { name: 'Read and discuss together' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to today/ })).toHaveAttribute('href', '/dashboard/parent');
    expect(state.request).toHaveBeenCalledTimes(1);
    expect(state.request).toHaveBeenCalledWith('/brain/daily-bread', { cache: 'no-store' });
    fireEvent.click(screen.getByRole('button', { name: 'Start family deep dive' }));
    expect(await screen.findByRole('heading', { name: 'Reviewed fixture section' })).toBeInTheDocument();
    expect(state.request).toHaveBeenCalledTimes(2);
    expect(state.request.mock.calls[1][0]).toBe('/brain/daily-bread/deep-dive');
    expect(JSON.parse(state.request.mock.calls[1][1].body).grade_level).toBe('family');
  });

  it('keeps the family passage during a deep-dive outage, with an explicit retry', async () => {
    state.account = { parent: { id: 'parent' }, student: null };
    state.request.mockResolvedValueOnce(Response.json(passage))
      .mockResolvedValueOnce(Response.json({}, { status: 503 }))
      .mockResolvedValueOnce(Response.json(study));
    render(<DailyBreadLessonPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Start family deep dive' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The deep-dive study could not load.');
    expect(screen.getByText(/Synthetic close rendering/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry family deep dive' }));
    expect(await screen.findByRole('heading', { name: 'Reviewed fixture section' })).toBeInTheDocument();
    expect(state.request).toHaveBeenCalledTimes(3);
  });

  it('preserves grade-specific automatic study for an enrolled learner', async () => {
    state.account = { parent: null, student: { id: 'learner', gradeLevel: '6' } };
    state.request.mockResolvedValueOnce(Response.json(passage)).mockResolvedValueOnce(Response.json(study));
    render(<DailyBreadLessonPage />);
    expect(await screen.findByRole('heading', { name: 'Reviewed fixture section' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to today/ })).toHaveAttribute('href', '/dashboard');
    expect(state.request).toHaveBeenCalledTimes(2);
    expect(JSON.parse(state.request.mock.calls[1][1].body).grade_level).toBe('6');
  });
});

// Retain the prior student-mode provenance and translation regressions.
const daily = { lessonTitle: 'A psalm of creation', bigIdea: 'Look closely at the text.', reference: 'Psalms 19:2', verse: 'The heavens recount the glory of El.', original: 'El', originalMeaning: 'God', context: 'A psalm.', readTogether: [], familyDiscussion: [], creditConnections: [], portfolioEvidence: [], originalText: 'Hebrew fixture', originalVersion: 'Source edition fixture', translationLabel: 'Close rendering from the Masoretic Hebrew source text' };
function respond(sections: Array<{heading: string; content: string}>) {
  state.account = { parent: null, student: { id: 'child', gradeLevel: '8' } };
  state.request.mockResolvedValueOnce(Response.json(daily)).mockResolvedValueOnce(Response.json({ is_fox: false, sections }));
}
describe('Daily Bread study sections', () => {
  it('hides old instruction fallback and empty sections while retaining the passage', async () => {
    respond([{ heading: 'Translation and Textual History', content: 'Compare named translations with the source wording. Record only documented variants or changes; label disputed claims and unknown motives honestly.' }, { heading: 'Empty study', content: ' ' }, { heading: 'Source wording', content: 'The supplied source uses El.' }]);
    render(<DailyBreadLessonPage />);
    expect(await screen.findByText('A psalm of creation')).toBeInTheDocument();
    await screen.findByText('The supplied source uses El.');
    expect(screen.queryByText('Translation and Textual History')).not.toBeInTheDocument();
    expect(screen.queryByText(/Compare named translations/)).not.toBeInTheDocument();
    expect(screen.queryByText('Empty study')).not.toBeInTheDocument();
  });
  it('shows the actual completed translation comparison', async () => {
    const content = 'The Hebrew uses El; the supplied English translation renders it as God.';
    respond([{ heading: 'Translation and Textual History', content }]);
    render(<DailyBreadLessonPage />);
    expect(await screen.findByText(content)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Translation and Textual History' })).toBeInTheDocument();
  });
});

function respondWith(dailyOverrides: Record<string, unknown>, study: Record<string, unknown>) {
  state.account = { parent: null, student: { id: 'child', gradeLevel: '8' } };
  state.request.mockResolvedValueOnce(Response.json({...daily, ...dailyOverrides}))
    .mockResolvedValueOnce(Response.json({is_fox: false, sections: [], ...study}));
}

describe('Daily Bread provenance and source availability', () => {
  it('does not quote an availability message or claim source text is present', async () => {
    respondWith({
      originalText: null, originalVersion: null,
      verse: 'A close English rendering is temporarily unavailable. Read the source text shown in the lesson.',
      translationLabel: 'Source text available; close rendering unavailable',
    }, {});
    const {container} = render(<DailyBreadLessonPage />);
    expect(await screen.findByText('Source verification unavailable')).toBeInTheDocument();
    expect(screen.getByText('The Hebrew source could not be verified right now. No unverified rendering is shown.')).toBeInTheDocument();
    expect(container.querySelector('blockquote')).toBeNull();
    expect(screen.queryByText('Source text available; close rendering unavailable')).not.toBeInTheDocument();
    expect(await screen.findByText(/The deeper study is temporarily unavailable/)).toBeInTheDocument();
  });

  it('shows the verified Hebrew edition without inventing a rendering', async () => {
    respondWith({
      originalText: 'Hebrew source fixture', originalVersion: 'Verified edition',
      verse: 'A close rendering is unavailable', translationLabel: 'Source text available; close rendering unavailable',
    }, {});
    const {container} = render(<DailyBreadLessonPage />);
    expect(await screen.findByText('Hebrew source fixture')).toHaveAttribute('dir', 'rtl');
    expect(screen.getByText('Source edition: Verified edition')).toBeInTheDocument();
    expect(container.querySelector('blockquote')).toBeNull();
  });

  it('labels a newly grounded rendering separately from the cached published Fox text', async () => {
    respondWith({
      verse: 'Published fixture', translationLabel: 'Everett Fox published translation',
      sourceTranslation: 'Published fixture', sourceVersion: 'Verified Everett Fox edition', isFoxTranslation: true,
    }, {hebrew_text: 'Hebrew study fixture', original_version: 'Study edition', direct_translation: 'New close rendering'});
    const {container} = render(<DailyBreadLessonPage />);
    expect(await screen.findByText('New close rendering', {exact: false})).toBeInTheDocument();
    expect(container.querySelector('blockquote')).toHaveTextContent('New close rendering');
    expect(screen.getByText('Close rendering from the Masoretic Hebrew source text')).toBeInTheDocument();
    expect(screen.getByText('Everett Fox comparison')).toBeInTheDocument();
    expect(screen.getByText('Published fixture')).toBeInTheDocument();
  });

  it('labels an actual published translation without falsely claiming the source is present', async () => {
    respondWith({
      originalText: null, originalVersion: null, verse: 'Published fixture',
      translationLabel: 'Everett Fox published translation', sourceVersion: 'Actual Fox edition',
      sourceTranslation: 'Published fixture', isFoxTranslation: true,
    }, {});
    const {container} = render(<DailyBreadLessonPage />);
    expect(await screen.findByText('Everett Fox published translation')).toBeInTheDocument();
    expect(container.querySelector('blockquote')).toHaveTextContent('Published fixture');
    expect(screen.getByText(/The Hebrew source is unavailable in this lesson/)).toBeInTheDocument();
    expect(screen.queryByText('Everett Fox comparison')).not.toBeInTheDocument();
  });
});

