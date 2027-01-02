import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ClassroomPlayer from '../ClassroomPlayer';
import { ClassroomRequestError } from '@/lib/classroom-client';
import type { ClassroomDrafts, ClassroomDraftValue, DraftChannel, ClassroomPosition, ClassroomScene, ClassroomState } from '@/lib/classroom-client';
const mocks = vi.hoisted(() => ({ submit: vi.fn(), review: vi.fn(), talk: vi.fn(), materials: vi.fn(), position: vi.fn(), getDrafts: vi.fn(), saveDraft: vi.fn() }));
vi.mock('@/lib/classroom-client', () => ({ submitClassroomResponse: mocks.submit, reviewClassroomResponse: mocks.review, talkToClassroom: mocks.talk, getSceneMaterials: mocks.materials, saveClassroomPosition: mocks.position, getClassroomDrafts: mocks.getDrafts, saveClassroomDraft: mocks.saveDraft, ClassroomRequestError: class extends Error { constructor(message: string, readonly retryAt?: number, readonly status?: number) { super(message); } } }));
const scene: ClassroomScene = {
  id: 'one', title: 'Compare two mixtures', type: 'quiz', content: 'Compare quantities using ratios.',
  key_points: [], actions: [{ role_id: 'adeline', text: 'What relationship do you notice?' }],
  learner_task: 'Explain your comparison.', success_criteria: ['Use multiplicative reasoning.'],
  family_roles: { elementary: 'Draw amounts.', middle: 'Compare ratios.', high_school: 'Justify scaling.' },
  question: { prompt: 'Which ratio equals 1:2?', choices: [{ id: 'a', label: '2:4' }, { id: 'b', label: '2:3' }] },
  simulation: null, materials: [], steps: [],
};
const state: ClassroomState = { phase: 'ready', title: 'Mixtures', classroom: {
  blueprint: { title: 'Mixtures', understanding: 'Ratios compare quantities.', essential_question: 'How can we compare mixtures?',
    demonstration: 'Explain a comparison.', integrated_tracks: ['APPLIED_MATHEMATICS'], next_revisit: 'Connect graphs.',
    roster: [{ id: 'adeline', name: 'Adeline', role: 'teacher', persona: 'Warm mentor.' }] },
  scenes: [scene, { ...scene, id: 'two', title: 'Apply it elsewhere' }],
} };

beforeEach(() => { window.localStorage.clear(); mocks.position.mockReset(); mocks.getDrafts.mockReset(); mocks.saveDraft.mockReset(); });

it('resumes the remembered page for the same learner and lesson', () => {
  window.localStorage.setItem('adeline:scene:child:unit', 'two');
  render(<ClassroomPlayer state={state} studentId="child" itemId="unit" grade="8" />);
  expect(screen.getByText('Apply it elsewhere')).toBeInTheDocument();
});

it('does not resume past an unanswered required page', () => {
  window.localStorage.setItem('adeline:scene:child:unit', 'two');
  const locked = { ...state, classroom: { ...state.classroom!, scenes: [{ ...scene, response_required: true }, state.classroom!.scenes[1]] } };
  render(<ClassroomPlayer state={locked} studentId="child" itemId="unit" grade="8" />);
  expect(screen.getByText('Compare two mixtures')).toBeInTheDocument();
});

describe('Fresh classroom', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('shows the lesson once while preserving spoken narration and distinct assistant dialogue', async () => {
    const speak = vi.fn();
    vi.stubGlobal('speechSynthesis', { cancel: vi.fn(), speak });
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(public text: string) {} });
    const narratedState: ClassroomState = { ...state, classroom: {
      ...state.classroom!,
      blueprint: { ...state.classroom!.blueprint, roster: [
        ...state.classroom!.blueprint.roster,
        { id: 'helper', name: 'Research partner', role: 'assistant', persona: 'Asks focused questions.' },
      ] },
      scenes: [{ ...scene, actions: [
        { role_id: 'adeline', text: scene.content, focus: 'content' },
        { role_id: 'helper', text: 'Which quantities would you compare?' },
      ] }],
    } };
    render(<ClassroomPlayer state={narratedState} studentId="child" itemId="unit" grade="8" />);
    expect(screen.getAllByText(scene.content)).toHaveLength(1);
    expect(screen.getByText('Which quantities would you compare?')).toBeInTheDocument();
    expect(screen.getByLabelText('Talk it through with Adeline')).toBeInTheDocument();
    fireEvent.click(await screen.findByText('Listen'));
    expect(speak).toHaveBeenCalledWith(expect.objectContaining({ text: scene.content }));
    const utterance = speak.mock.calls[0][0];
    const { act } = await import('@testing-library/react');
    act(() => utterance.onstart());
    expect(screen.getByText(scene.content).className).toContain('ring-2');
    act(() => utterance.onend());
    expect(screen.getByText(scene.content).className).not.toContain('ring-2');
  });
  it('shows attached book and map resources on their own page only', async () => {
    const pages: ClassroomState = { ...state, classroom: { ...state.classroom!, scenes: [
      { ...scene, resources: [
        { id: 'book', kind: 'link', title: 'Read Julius Caesar', url: 'https://www.gutenberg.org/ebooks/1120' },
        { id: 'map', kind: 'image', title: 'Roman Republic in 44 BCE', url: 'https://commons.wikimedia.org/wiki/File:map.svg', image_url: 'https://upload.wikimedia.org/map.svg', attribution: 'Map author' },
      ] },
      { ...scene, id: 'two', title: 'New question', resources: [] },
    ] } };
    render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
    expect(screen.getByRole('img', { name: 'Roman Republic in 44 BCE' })).toHaveAttribute('src', 'https://upload.wikimedia.org/map.svg');
    expect(screen.getByText(/Open the reading or source/)).toHaveAttribute('href', 'https://www.gutenberg.org/ebooks/1120');
    fireEvent.click(screen.getByText('Next'));
    expect(screen.getByText('New question')).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Roman Republic in 44 BCE' })).not.toBeInTheDocument();
  });
  it('shows reviewed historical excerpts separately from metadata and only on the selected page', () => {
    const originalText = 'The United States solemnly guarantee to the Cherokee nation, all their lands not hereby ceded.';
    const pages: ClassroomState = { ...state, classroom: { ...state.classroom!, scenes: [
      { ...scene, resources: [
        { id: 'history:holston-treaty-1791', kind: 'link', title: 'Treaty of Holston, 1791', evidence_scope: 'link_metadata',
          content: 'Treaty text specifies territorial limits.', url: 'https://treaties.okstate.edu/treaties/treaty-with-the-cherokee-1791-0029',
          source_claim_boundary: 'Written commitments are not proof of fulfillment.',
          reviewed_excerpt: { text: originalText, locator: 'Article VII, 7 Stat. 40.', rights_basis: 'Historical treaty text of 1791; public domain in the United States.',
            reviewed_on: '2026-12-30', corroboration_url: 'https://www.govinfo.gov/content/pkg/STATUTE-7/pdf/STATUTE-7.pdf#page=54' },
        },
      ] },
      { ...scene, id: 'two', title: 'New question', resources: [] },
    ] } };
    render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
    expect(screen.getByText(/Source description · open the original/)).toBeInTheDocument();
    expect(screen.getByText('Treaty text specifies territorial limits.')).toBeInTheDocument();
    expect(screen.getByText(/Reviewed primary-source excerpt · not the full document/)).toBeInTheDocument();
    expect(screen.getByText(originalText).closest('blockquote')).toBeInTheDocument();
    expect(screen.getByText('Article VII, 7 Stat. 40.')).toBeInTheDocument();
    expect(screen.getByText(/Written commitments are not proof of fulfillment/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Compare with published treaty text' })).toHaveAttribute('href', 'https://www.govinfo.gov/content/pkg/STATUTE-7/pdf/STATUTE-7.pdf#page=54');
    fireEvent.click(screen.getByText('Next'));
    expect(screen.queryByText(originalText)).not.toBeInTheDocument();
  });
  it('loads actual promised examples and keeps a slow response on its original page', async () => {
    let deliver!: (value: unknown) => void;
    mocks.materials.mockReturnValueOnce(new Promise(resolve => { deliver = resolve; }));
    const pages: ClassroomState = { ...state, classroom: { ...state.classroom!, blueprint: {
      ...state.classroom!.blueprint, roster: [...state.classroom!.blueprint.roster, { id: 'elara', name: 'Elara', role: 'assistant', persona: 'Provides examples.' }],
    }, scenes: [
      { ...scene, actions: [{ role_id: 'elara', text: "I've prepared examples of each rhetorical appeal." }] },
      { ...scene, id: 'two', title: 'New question' },
    ] } };
    render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
    await waitFor(() => expect(mocks.materials).toHaveBeenCalledWith('child', 'unit', 'one'));
    fireEvent.click(screen.getByText('Next'));
    deliver([{ id: 'ethos', kind: 'text', title: 'Ethos example', content: 'A builder explains how their experience helps evaluate a foundation.' }]);
    expect(screen.queryByText('Ethos example')).not.toBeInTheDocument();
    fireEvent.click(screen.getByText('Previous'));
    expect(await screen.findByText('Ethos example')).toBeInTheDocument();
  });
  it('keeps a quiz answer on the page until it is saved and shows server feedback', async () => {
    mocks.submit.mockResolvedValue({ saved: true, correct: true, review: 'Both quantities doubled.' });
    render(<ClassroomPlayer state={state} studentId="child" itemId="unit" grade="8" />);
    expect(screen.getByText('Adeline')).toBeTruthy();
    expect(screen.queryByText('Both quantities doubled.')).toBeNull();
    fireEvent.click(screen.getByLabelText('2:4'));
    expect((screen.getByText('Next') as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByText('Check and save'));
    await waitFor(() => expect(screen.getByText(/Both quantities doubled/)).toBeTruthy());
    expect(mocks.submit).toHaveBeenCalledWith('child', 'unit', 'one', 'a', expect.any(String));
    expect((screen.getByText('Next') as HTMLButtonElement).disabled).toBe(false);
  });
  it('asks Adeline about the current scene and displays her saved answer', async () => {
    mocks.talk.mockResolvedValue({ key: 'q', question: 'Why multiply?', answer: 'Compare equal groups.', teaching_move: 'explain' });
    render(<ClassroomPlayer state={state} studentId="child" itemId="unit" grade="8" />);
    fireEvent.change(screen.getByLabelText('Talk it through with Adeline'), { target: { value: 'Why multiply?' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('Compare equal groups.')).toBeTruthy());
    expect(mocks.talk).toHaveBeenCalledWith('child', 'unit', 'one', 'Why multiply?', expect.any(String));
  });
  it('saves sorting choices, shows feedback only after submission, and restores choices after reopening', async () => {
    const sorting = { instruction: 'Sort these samples.', categories: [{ id: 'solid', label: 'Solid' }, { id: 'liquid', label: 'Liquid' }], items: [{ id: 'rock', label: 'Rock' }, { id: 'water', label: 'Water' }] };
    const sortingState: ClassroomState = { ...state, classroom: { ...state.classroom!, scenes: [{ ...scene, type: 'interactive', question: null, sorting }, state.classroom!.scenes[1]] } };
    mocks.submit.mockResolvedValue({ saved: true, correct: true, review: '2 of 2 classifications match.', items: [{ item_id: 'rock', correct: true, explanation: 'The rock retains its shape.' }] });
    const view = render(<ClassroomPlayer state={sortingState} studentId="child" itemId="unit" grade="3" />);
    expect(screen.queryByText(/retains its shape/)).not.toBeInTheDocument();
    expect(screen.getByText('Check and save')).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Category for Rock'), { target: { value: 'solid' } });
    expect(screen.getByText('Check and save')).toBeDisabled();
    expect(screen.getByText('Next')).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Category for Water'), { target: { value: 'liquid' } });
    fireEvent.click(screen.getByText('Check and save'));
    await screen.findByText(/retains its shape/);
    expect(mocks.submit).toHaveBeenLastCalledWith('child', 'unit', 'one', '{"rock":"solid","water":"liquid"}', expect.any(String));
    fireEvent.click(screen.getByText('Next'));
    fireEvent.click(screen.getByText('Previous'));
    expect(screen.getByLabelText('Category for Rock')).toHaveValue('solid');
    view.unmount();
    render(<ClassroomPlayer state={{ ...sortingState, responses: { one: { text: '{"rock":"solid","water":"liquid"}', feedback: { saved: true, review: 'Saved.' } } } }} studentId="child" itemId="unit" grade="3" />);
    await waitFor(() => expect(screen.getByLabelText('Category for Water')).toHaveValue('liquid'));
  });
  it('requests a small hint through the saved coaching conversation', async () => {
    mocks.talk.mockResolvedValue({ key: 'hint', question: 'A hint', answer: 'Try comparing equal groups in another example.', teaching_move: 'scaffold' });
    render(<ClassroomPlayer state={state} studentId="child" itemId="unit" grade="8" />);
    fireEvent.click(screen.getByText('Give me a hint'));
    await screen.findByText('Try comparing equal groups in another example.');
    expect(mocks.talk).toHaveBeenLastCalledWith('child', 'unit', 'one', expect.stringContaining('different example'), expect.any(String));
  });

  it('saves a prediction before showing the lab and protects unsaved model changes during navigation', async () => {
    mocks.submit.mockResolvedValue({ saved: true, review: 'Saved.' });
    const labState: ClassroomState = { ...state, classroom: { ...state.classroom!, scenes: [{ ...scene, question: null, type: 'interactive', interaction: { kind: 'water_heating', prediction_prompt: 'What will change?', observation_prompt: 'Explain your result.', nodes: [], edges: [], formula: 'H2O' } }, state.classroom!.scenes[1]] } };
    render(<ClassroomPlayer state={labState} studentId="child" itemId="unit" grade="8" />);
    fireEvent.change(screen.getByLabelText('Your prediction'), { target: { value: 'The temperature will rise.' } });
    expect(screen.getByText('Next')).toBeDisabled();
    fireEvent.click(screen.getByText('Save prediction and explore'));
    await screen.findByLabelText('Energy added');
    expect(mocks.submit).toHaveBeenLastCalledWith('child', 'unit', 'one', 'The temperature will rise.', expect.any(String), expect.objectContaining({ stage: 'prediction' }));
    fireEvent.change(screen.getByLabelText('Energy added'), { target: { value: '20.9' } });
    expect(screen.getByText('Next')).toBeDisabled();
    fireEvent.click(screen.getByText('Record this result'));
    fireEvent.change(screen.getByLabelText('Your observations'), { target: { value: 'Energy changed the phase while temperature stayed zero.' } });
    fireEvent.click(screen.getByText('Save observations and results'));
    await waitFor(() => expect(screen.getByText('Next')).not.toBeDisabled());
    fireEvent.click(screen.getByText('Next')); fireEvent.click(screen.getByText('Previous'));
    expect(screen.getByLabelText('Energy added')).toHaveValue('20.9');
    expect(screen.getByLabelText('Your observations')).toHaveValue('Energy changed the phase while temperature stayed zero.');
  });
  it('pauses after each narration part and offers learner-controlled continuation', async () => {
    const speak = vi.fn(), pause = vi.fn(), resume = vi.fn();
    vi.stubGlobal('speechSynthesis', { cancel: vi.fn(), speak, pause, resume });
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(public text: string) {} });
    const pages = { ...state, classroom: { ...state.classroom!, scenes: [{ ...scene, actions: [{ role_id: 'adeline', text: 'First, make a prediction.' }, { role_id: 'adeline', text: 'Now inspect the result.' }] }] } };
    render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
    fireEvent.click(await screen.findByText('Listen'));
    expect(speak).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText('Pause narration')); expect(pause).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText('Resume narration')); expect(resume).toHaveBeenCalledTimes(1);
    const { act } = await import('@testing-library/react');
    act(() => speak.mock.calls[0][0].onend());
    expect(speak).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText('Continue narration'));
    expect(speak).toHaveBeenLastCalledWith(expect.objectContaining({ text: 'Now inspect the result.' }));
  });

});

it('paces a visual reveal without speech and opens the investigation after a saved prediction', async () => {
  mocks.submit.mockResolvedValue({ saved: true, review: 'Prediction saved.' });
  const staged: ClassroomState = {
    ...state, classroom: {
      ...state.classroom!,
      scenes: [
        { ...scene, type: 'pbl', question: null, response_required: true },
        {
          ...scene, id: 'layers', type: 'slide', question: null,
          actions: [
            { role_id: 'adeline', kind: 'pause', text: 'Predict which layer settles first.' },
            { role_id: 'adeline', kind: 'reveal', target_id: 'layers', text: 'Compare both layers now.' },
          ],
          visual: {
            reading: 'The upper water is fresher.',
            elements: [{ id: 'layers', type: 'layer_stack', labels: ['Fresher surface water', 'Saltier deep water'] }],
          },
        },
      ],
    },
  };
  render(<ClassroomPlayer state={staged} studentId="child" itemId="estuary" grade="8" />);
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Your response'), { target: { value: 'My prediction' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save my work' }));
  await screen.findByText('Prediction saved.');
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(screen.queryByText('Fresher surface water')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Show the teaching steps' }));
  expect(screen.getByText('Predict which layer settles first.')).toBeInTheDocument();
  expect(screen.queryByText('The upper water is fresher.')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next part' }));
  expect(screen.getByText('Fresher surface water')).toBeInTheDocument();
  expect(screen.getByText('The upper water is fresher.')).toBeInTheDocument();
});

it('advances after a required answer saves while its learning review is still pending', async () => {
  mocks.submit.mockResolvedValueOnce({ saved: true, correct: true, review: 'Both quantities doubled.', submission_key: 'saved-attempt' });
  mocks.review.mockReturnValueOnce(new Promise(() => {}));
  const required = { ...state, classroom: { ...state.classroom!, scenes: [{ ...scene, response_required: true }, state.classroom!.scenes[1]] } };
  render(<ClassroomPlayer state={required} studentId="child" itemId="unit" grade="8" />);
  fireEvent.click(screen.getByLabelText('2:4'));
  fireEvent.click(screen.getByText('Check and save'));
  await screen.findByText(/Both quantities doubled/);
  expect(mocks.review).toHaveBeenCalledWith('child', 'unit', 'saved-attempt');
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(screen.getByRole('heading', { name: 'Apply it elsewhere' })).toHaveFocus();
});

it('replaces a failed image with a readable description and finishes teaching without looping', () => {
  const illustrated: ClassroomScene = { ...scene, type: 'slide', question: null, visual: {
    reading: 'This chart compares two mixtures.',
    elements: [{ id: 'picture', type: 'image', url: 'https://example.com/missing.png', alt: 'Two cups side by side.' }],
  } };
  const pages = { ...state, classroom: { ...state.classroom!, scenes: [illustrated, state.classroom!.scenes[1]] } };
  render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
  fireEvent.error(screen.getByRole('img', { name: 'Two cups side by side.' }));
  expect(screen.getByText('Image unavailable. Two cups side by side.')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Show the teaching steps' }));
  expect(screen.getByText('Teaching steps complete')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Next part' })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled();
});


it('uses the acknowledged server page instead of stale local storage', () => {
  window.localStorage.setItem('adeline:scene:child:unit', 'one');
  render(<ClassroomPlayer state={{ ...state, position: { scene_id: 'two', revision: 5 } }} studentId="child" itemId="unit" grade="8" />);
  expect(screen.getByText('Apply it elsewhere')).toBeInTheDocument();
  expect(screen.getByText('Place saved to your account.')).toBeInTheDocument();
  expect(mocks.position).not.toHaveBeenCalled();
});

it('imports local position once and serializes very rapid page changes', async () => {
  let deliver!: (value: ClassroomPosition) => void;
  mocks.position.mockReturnValueOnce(new Promise(resolve => { deliver = resolve; }));
  mocks.position.mockResolvedValueOnce({ scene_id: 'one', revision: 2 });
  window.localStorage.setItem('adeline:scene:child:unit', 'two');
  render(<ClassroomPlayer state={{ ...state, position: { scene_id: null, revision: 0 } }} studentId="child" itemId="unit" grade="8" />);
  expect(mocks.position).toHaveBeenCalledWith('child', 'unit', 'two', 0);
  fireEvent.click(screen.getByRole('button', { name: 'Previous' }));
  expect(mocks.position).toHaveBeenCalledTimes(1);
  await act(async () => { deliver({ scene_id: 'two', revision: 1 }); });
  await waitFor(() => expect(mocks.position).toHaveBeenLastCalledWith('child', 'unit', 'one', 1));
  expect(await screen.findByText('Place saved to your account.')).toBeInTheDocument();
});

it('exposes failed sync and retries the same revision without awarding evidence', async () => {
  mocks.position.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ scene_id: 'two', revision: 4 });
  render(<ClassroomPlayer state={{ ...state, position: { scene_id: 'one', revision: 3 } }} studentId="child" itemId="unit" grade="8" />);
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(await screen.findByText('Your page change has not synced.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Retry page sync' }));
  expect(await screen.findByText('Place saved to your account.')).toBeInTheDocument();
  expect(mocks.position.mock.calls).toEqual([['child', 'unit', 'two', 3], ['child', 'unit', 'two', 3]]);
});

it('does not silently overwrite a conflicting checkpoint', async () => {
  mocks.position.mockRejectedValueOnce(new ClassroomRequestError('conflict', undefined, 409));
  render(<ClassroomPlayer state={{ ...state, position: { scene_id: 'one', revision: 3 } }} studentId="child" itemId="unit" grade="8" />);
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(await screen.findByText(/Your saved place changed on another device/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Reopen saved classroom' })).toBeEnabled();
  expect(mocks.position).toHaveBeenCalledTimes(1);
});

it('does not inherit another learner’s selected page when the account changes', () => {
  const view = render(<ClassroomPlayer state={{ ...state, position: { scene_id: 'two', revision: 1 } }} studentId="child" itemId="unit" grade="8" />);
  expect(screen.getByText('Apply it elsewhere')).toBeInTheDocument();
  view.rerender(<ClassroomPlayer state={{ ...state, position: { scene_id: 'one', revision: 4 } }} studentId="sibling" itemId="unit" grade="8" />);
  expect(screen.getByText('Compare two mixtures')).toBeInTheDocument();
  expect(mocks.position).not.toHaveBeenCalled();
});


function draftValue(text: string, key: string, activity: ClassroomDraftValue['activity'] = null, base: string | null = null): ClassroomDraftValue {
  return { text, submission_key: key, activity, base_submission_key: base };
}

const syncedState: ClassroomState = { ...state, drafts_available: true };

it('reopens private quiz and question drafts without submitting or unlocking required work', async () => {
  const required = { ...syncedState, classroom: { ...syncedState.classroom!, scenes: [{ ...scene, response_required: true }, state.classroom!.scenes[1]] } };
  mocks.getDrafts.mockResolvedValue({ one: {
    work: { revision: 2, value: draftValue('a', 'recovered-answer') },
    question: { revision: 1, value: draftValue('Why double both?', 'recovered-question') },
  } });
  mocks.submit.mockClear(); mocks.talk.mockClear();
  render(<ClassroomPlayer state={required} studentId="child" itemId="unit" grade="8" />);
  expect(await screen.findByLabelText('2:4')).toBeChecked();
  expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue('Why double both?');
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  expect(mocks.submit).not.toHaveBeenCalled();
  expect(mocks.talk).not.toHaveBeenCalled();
  expect(mocks.saveDraft).not.toHaveBeenCalled();
  mocks.submit.mockResolvedValueOnce({ saved: true, review: 'Saved answer.', submission_key: 'recovered-answer' });
  mocks.review.mockResolvedValueOnce(undefined);
  fireEvent.click(screen.getByText('Check and save'));
  await screen.findByText(/Saved answer/);
  expect(mocks.submit).toHaveBeenLastCalledWith('child', 'unit', 'one', 'a', 'recovered-answer', undefined, 2);
  expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue('Why double both?');
});

it('automatically saves unfinished answer and question separately and restores them after reopening', async () => {
  const saved: ClassroomDrafts = {};
  mocks.getDrafts.mockImplementation(async () => structuredClone(saved));
  mocks.saveDraft.mockImplementation(async (_student: string, _item: string, page: string, channel: DraftChannel, revision: number, value: ClassroomDraftValue | null) => {
    const receipt = { revision: revision + 1, value };
    (saved[page] ??= {})[channel] = receipt;
    return receipt;
  });
  mocks.submit.mockClear(); mocks.talk.mockClear();
  const first = render(<ClassroomPlayer state={syncedState} studentId="child" itemId="unit" grade="8" />);
  fireEvent.click(await screen.findByLabelText('2:3'));
  fireEvent.change(screen.getByLabelText('Talk it through with Adeline'), { target: { value: 'I am not sure.' } });
  expect(await screen.findByText('Draft saved to your account — not submitted.')).toBeInTheDocument();
  expect(saved.one.work?.value?.text).toBe('b');
  expect(saved.one.question?.value?.text).toBe('I am not sure.');
  expect(mocks.submit).not.toHaveBeenCalled();
  expect(mocks.talk).not.toHaveBeenCalled();
  first.unmount();
  render(<ClassroomPlayer state={syncedState} studentId="child" itemId="unit" grade="8" />);
  expect(await screen.findByLabelText('2:3')).toBeChecked();
  expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue('I am not sure.');
  expect(JSON.stringify(window.localStorage)).not.toContain('I am not sure.');
});

it('keeps the same recovered submission key after a lost formal-save receipt', async () => {
  mocks.getDrafts.mockResolvedValue({ one: { work: { revision: 3, value: draftValue('a', 'stable-answer') } } });
  mocks.submit.mockReset();
  mocks.submit.mockRejectedValueOnce(new Error('Connection interrupted')).mockResolvedValueOnce({ saved: true, review: 'Saved after retry.' });
  render(<ClassroomPlayer state={syncedState} studentId="child" itemId="unit" grade="8" />);
  await waitFor(() => expect(screen.getByLabelText('2:4')).toBeChecked());
  fireEvent.click(screen.getByText('Check and save'));
  await screen.findByText('Connection interrupted');
  fireEvent.click(screen.getByText('Check and save'));
  await screen.findByText(/Saved after retry/);
  expect(mocks.submit.mock.calls).toEqual([
    ['child', 'unit', 'one', 'a', 'stable-answer', undefined, 3],
    ['child', 'unit', 'one', 'a', 'stable-answer', undefined, 3],
  ]);
  expect(mocks.saveDraft).not.toHaveBeenCalled();
});

it('restores a partial model observation, slider and recorded trials without submitting them', async () => {
  const lab = { ...scene, question: null, type: 'interactive' as const, interaction: { kind: 'water_heating' as const, prediction_prompt: 'What will change?', observation_prompt: 'Explain your result.', nodes: [], edges: [], formula: 'H2O' as const } };
  const prediction = { stage: 'prediction' as const, prediction: 'The temperature will rise.', inputs: {}, trials: [] };
  const labState = { ...syncedState, classroom: { ...state.classroom!, scenes: [lab, state.classroom!.scenes[1]] },
    responses: { one: { text: prediction.prediction, activity: prediction, feedback: { saved: true, review: 'Prediction saved.', submission_key: 'official-prediction' } } } };
  mocks.getDrafts.mockResolvedValue({ one: { work: { revision: 3, value: draftValue('Some ice melted.', 'model-draft', { ...prediction, stage: 'observation', inputs: { energy_kj: 20.9 }, trials: [{ energy_kj: 4.2 }, { energy_kj: 20.9 }] }, 'official-prediction') } } });
  mocks.saveDraft.mockImplementation(async (_s, _i, _p, _c, revision, value) => ({ revision: revision + 1, value }));
  mocks.submit.mockClear();
  render(<ClassroomPlayer state={labState} studentId="child" itemId="unit" grade="8" />);
  expect(await screen.findByLabelText('Energy added')).toHaveValue('20.9');
  expect(screen.getByLabelText('Your observations')).toHaveValue('Some ice melted.');
  expect(screen.getByRole('list', { name: 'Recorded trials' }).children).toHaveLength(2);
  expect(mocks.submit).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Energy added'), { target: { value: '37.6' } });
  fireEvent.click(screen.getByText('Record this result'));
  await waitFor(() => expect(mocks.saveDraft).toHaveBeenCalledWith('child', 'unit', 'one', 'work', 3,
    expect.objectContaining({ base_submission_key: 'official-prediction', text: 'Some ice melted.', activity: expect.objectContaining({ inputs: { energy_kj: 37.6 }, trials: [{ energy_kj: 4.2 }, { energy_kj: 20.9 }, { energy_kj: 37.6 }] }) })));
  expect(mocks.submit).not.toHaveBeenCalled();
});

it('warns when a draft fails to sync, retries it, and never automatically overwrites a conflict', async () => {
  mocks.getDrafts.mockResolvedValue({});
  mocks.saveDraft.mockRejectedValueOnce(new Error('offline')).mockImplementationOnce(async (_s, _i, _p, _c, revision, value) => ({ revision: revision + 1, value }));
  mocks.submit.mockClear();
  render(<ClassroomPlayer state={syncedState} studentId="child" itemId="unit" grade="8" />);
  fireEvent.click(await screen.findByLabelText('2:4'));
  expect(await screen.findByText('Draft is not synced. Keep this page open and retry.')).toBeInTheDocument();
  fireEvent.click(screen.getByText('Retry draft sync'));
  expect(await screen.findByText('Draft saved to your account — not submitted.')).toBeInTheDocument();
  expect(screen.getByLabelText('2:4')).toBeChecked();
  expect(mocks.saveDraft.mock.calls[0]).toEqual(mocks.saveDraft.mock.calls[1]);
  mocks.saveDraft.mockRejectedValueOnce(new ClassroomRequestError('conflict', undefined, 409));
  fireEvent.click(screen.getByLabelText('2:3'));
  expect(await screen.findByText(/Your draft or submitted work changed elsewhere/)).toBeInTheDocument();
  expect(screen.getByLabelText('2:3')).toBeChecked();
  expect(mocks.saveDraft).toHaveBeenCalledTimes(3);
  expect(mocks.submit).not.toHaveBeenCalled();
});

it('drops recovered private drafts when the active account changes', async () => {
  mocks.getDrafts.mockResolvedValueOnce({ one: { question: { revision: 1, value: draftValue('Private question', 'private-key') } } }).mockResolvedValueOnce({});
  const view = render(<ClassroomPlayer state={syncedState} studentId="child" itemId="unit" grade="8" />);
  await waitFor(() => expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue('Private question'));
  view.rerender(<ClassroomPlayer state={syncedState} studentId="sibling" itemId="unit" grade="8" />);
  await waitFor(() => expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue(''));
  expect(mocks.saveDraft).not.toHaveBeenCalled();
});


it('restores incomplete sorting choices without grading or completing the required page', async () => {
  const sortingScene: ClassroomScene = { ...scene, type: 'interactive', question: null, response_required: true, sorting: {
    instruction: 'Sort these materials.', categories: [{ id: 'solid', label: 'Solid' }, { id: 'liquid', label: 'Liquid' }],
    items: [{ id: 'rock', label: 'Rock' }, { id: 'water', label: 'Water' }],
  } };
  mocks.getDrafts.mockResolvedValue({ one: { work: { revision: 1, value: draftValue('{"rock":"solid"}', 'sorting-draft') } } });
  mocks.submit.mockClear();
  render(<ClassroomPlayer state={{ ...syncedState, classroom: { ...state.classroom!, scenes: [sortingScene, state.classroom!.scenes[1]] } }} studentId="child" itemId="unit" grade="3" />);
  expect(await screen.findByLabelText('Category for Rock')).toHaveValue('solid');
  expect(screen.getByLabelText('Category for Water')).toHaveValue('');
  expect(screen.getByText('Check and save')).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  expect(mocks.submit).not.toHaveBeenCalled();
});

it('restores an unsent prediction without revealing the model', async () => {
  const lab = { ...scene, type: 'interactive' as const, question: null, response_required: true, interaction: { kind: 'water_heating' as const, prediction_prompt: 'What will change?', observation_prompt: 'Explain your result.', nodes: [], edges: [], formula: 'H2O' as const } };
  mocks.getDrafts.mockResolvedValue({ one: { work: { revision: 1, value: draftValue('Ice will melt.', 'prediction-draft', { stage: 'prediction', prediction: 'Ice will melt.', inputs: {}, trials: [] }) } } });
  mocks.submit.mockClear();
  render(<ClassroomPlayer state={{ ...syncedState, classroom: { ...state.classroom!, scenes: [lab, state.classroom!.scenes[1]] } }} studentId="child" itemId="unit" grade="8" />);
  expect(await screen.findByLabelText('Your prediction')).toHaveValue('Ice will melt.');
  expect(screen.queryByLabelText('Energy added')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  expect(mocks.submit).not.toHaveBeenCalled();
});

it('retries an unsent question with its recovered key after a provider failure', async () => {
  mocks.getDrafts.mockResolvedValue({ one: { question: { revision: 2, value: draftValue('Why does this work?', 'stable-question') } } });
  mocks.talk.mockClear();
  mocks.talk.mockRejectedValueOnce(new Error('Adeline is unavailable')).mockResolvedValueOnce({ key: 'stable-question', question: 'Why does this work?', answer: 'Try comparing equal groups.', teaching_move: 'explain' });
  render(<ClassroomPlayer state={syncedState} studentId="child" itemId="unit" grade="8" />);
  expect(await screen.findByLabelText('Talk it through with Adeline')).toHaveValue('Why does this work?');
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  await screen.findByText('Adeline is unavailable');
  expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue('Why does this work?');
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  await screen.findByText('Try comparing equal groups.');
  expect(mocks.talk.mock.calls).toEqual([
    ['child', 'unit', 'one', 'Why does this work?', 'stable-question', 2],
    ['child', 'unit', 'one', 'Why does this work?', 'stable-question', 2],
  ]);
  expect(screen.getByLabelText('Talk it through with Adeline')).toHaveValue('');
  expect(mocks.saveDraft).not.toHaveBeenCalled();
});


const visualTracks = ['CREATION_SCIENCE','HEALTH_NATUROPATHY','HOMESTEADING','GOVERNMENT_ECONOMICS','JUSTICE_CHANGEMAKING','DISCIPLESHIP','TRUTH_HISTORY','ENGLISH_LITERATURE','APPLIED_MATHEMATICS','CREATIVE_ECONOMY'] as const;
it.each(visualTracks)('uses the same notebook and independent work gate for %s', track => {
  mocks.submit.mockClear();
  const illustrated: ClassroomScene = { ...scene, type: 'slide', question: null, response_required: true,
    key_points: ['Observation and inference differ.'],
    visual: { reading: 'Follow the order shown.', elements: [{ id:'process', type:'process', text:'Investigation', alt:'Two ordered steps.', labels:['Observe','Explain'] }] },
  };
  const pages: ClassroomState = { ...state, classroom: { ...state.classroom!,
    blueprint: { ...state.classroom!.blueprint, integrated_tracks:[track] },
    scenes:[illustrated,state.classroom!.scenes[1]],
  } };
  const print = vi.spyOn(window,'print').mockImplementation(()=>{});
  render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
  expect(screen.getByRole('button',{name:'Visual notebook'})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByRole('region',{name:'Notebook key ideas'})).toHaveTextContent('Observation and inference differ.');
  expect(screen.getByText('Observe')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Your response'),{target:{value:'My independent work'}});
  fireEvent.click(screen.getByRole('button',{name:'Reading'}));
  expect(screen.getByText(illustrated.content)).toBeVisible();
  expect(screen.getByLabelText('Your response')).toHaveValue('My independent work');
  fireEvent.click(screen.getByRole('button',{name:'Guided teaching'}));
  expect(screen.getByText(illustrated.content)).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Print notes'}));
  expect(print).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText('Your response').closest('[data-notebook-print]')).toBeNull();
  expect(screen.getByRole('button',{name:'Next'})).toBeDisabled();
  expect(mocks.submit).not.toHaveBeenCalled();
  print.mockRestore();
});

it('does not reveal staged material by changing modes or offer a premature print', () => {
  const illustrated: ClassroomScene = {...scene,type:'slide',question:null,actions:[{role_id:'adeline',kind:'reveal',target_id:'hidden',text:'Now reveal the model.'}], visual:{reading:'Interpret the model.',elements:[{id:'hidden',type:'fraction_area',text:'Hidden model',alt:'Half',values:[1,2]}]}};
  const pages = {...state,classroom:{...state.classroom!,scenes:[illustrated]}};
  render(<ClassroomPlayer state={pages} studentId="child" itemId="unit" grade="8" />);
  for(const mode of ['Reading','Guided teaching','Visual notebook']){
    fireEvent.click(screen.getByRole('button',{name:mode}));
    expect(screen.queryByText('Hidden model')).not.toBeInTheDocument();
    expect(screen.queryByRole('button',{name:'Print notes'})).not.toBeInTheDocument();
  }
  fireEvent.click(screen.getByRole('button',{name:'Show the teaching steps'}));
  expect(screen.getByText('Hidden model')).toBeVisible();
  expect(screen.getByRole('button',{name:'Print notes'})).toBeVisible();
});
