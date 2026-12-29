import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DailyBreadLessonPage from '../page';
vi.mock('@/lib/useStudent', () => {
  const student = { id: 'child', gradeLevel: '8' };
  return { useStudent: () => ({ student }) };
});
afterEach(() => vi.unstubAllGlobals());
const daily = { lessonTitle: 'A psalm of creation', bigIdea: 'Look closely at the text.', reference: 'Psalms 19:2', verse: 'The heavens recount the glory of El.', original: 'El', originalMeaning: 'God', context: 'A psalm.', readTogether: [], familyDiscussion: [], creditConnections: [], portfolioEvidence: [], originalText: 'Hebrew fixture', originalVersion: 'Source edition fixture', translationLabel: 'Close rendering from the Masoretic Hebrew source text' };
function respond(sections: Array<{heading: string; content: string}>) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json(daily)).mockResolvedValueOnce(Response.json({ is_fox: false, sections })));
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
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json({...daily, ...dailyOverrides}))
    .mockResolvedValueOnce(Response.json({is_fox: false, sections: [], ...study})));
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
