import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import TodayPage from '../page';
import CanonicalLessonPage from '../lesson/[taskId]/page';
import * as brain from '@/lib/brain-client';
import * as classroom from '@/lib/classroom-client';
import { unitApi } from '@/components/classroom/UnitBuilder';
vi.mock('@/lib/classroom-client', async importOriginal => ({
  ...await importOriginal<typeof import('@/lib/classroom-client')>(),
  getClassroom: vi.fn(),
  prepareClassroom: vi.fn(),
  listClassrooms: vi.fn(),
  listUnitMaps: vi.fn(),
}));
vi.mock('@/components/classroom/ClassroomPlayer', () => ({ default: ({ state }: {state: {title:string}}) => <div>Saved classroom: {state.title}</div> }));

const route = vi.hoisted(() => ({ taskId: 'today-1' }));
vi.mock('next/navigation', () => ({ useParams: () => route }));
vi.mock('@/components/classroom/UnitBuilder', () => ({
  default: ({ initial }: { initial: { request: {topic:string} } }) => <div>Saved unit: {initial.request.topic}</div>,
  unitApi: vi.fn(),
  makeUnit: vi.fn(),
}));
vi.mock('@/lib/useStudent', () => ({
  useStudent: () => ({
    loading: false,
    student: { id: 'student-1', name: 'Test Learner', gradeLevel: '8' },
  }),
}));
vi.mock('@/components/lessons/FamilyCanonicalLesson', () => ({
  default: ({ lesson }: { lesson: { title: string } }) => <div>Saved lesson: {lesson.title}</div>,
}));
vi.mock('@/lib/brain-client', async () => {
  const actual = await vi.importActual<typeof import('@/lib/brain-client')>('@/lib/brain-client');
  return {
    ...actual,
    peekLearningPlan: vi.fn(),
    getSavedTodayPlan: vi.fn(),
    getLearningPlan: vi.fn(),
    getRecentTranscript: vi.fn(),
    getSavedExperience: vi.fn(),
    buildExperience: vi.fn(),
  };
});

const plan = {
  plan_version: 10,
  student_id: 'student-1',
  suggestions: [{
    id: 'today-1', title: 'Creek evidence', track: 'CREATION_SCIENCE',
    description: 'Compare the records.', emoji: '🔬', priority: 1,
    source: 'zpd', mission_kind: 'learning_mission', success_criteria: [],
    sequence_policy: 'HARD', sequence_state: 'READY', prerequisite_readiness: 1,
    prerequisite_concept_ids: [], prerequisite_standard_ids: [], bridge_required: false,
    delivery_mode: 'FAMILY_INVESTIGATION', shared_investigation_id: 'family-1-week-1',
    individual_skill_targets: [], slot: 'science',
  }, {
    id: 'history-1', title: 'The Poison Squad: Who Was Allowed to Poison Your Food?', track: 'TRUTH_HISTORY',
    description: 'Volunteers ate food with hidden chemicals.', emoji: '📜', priority: 1,
    source: 'family', mission_kind: 'family_investigation', success_criteria: [],
    sequence_policy: 'OPEN', sequence_state: 'OPEN', prerequisite_readiness: 1,
    prerequisite_concept_ids: [], prerequisite_standard_ids: [], bridge_required: false,
    delivery_mode: 'FAMILY_INVESTIGATION', shared_investigation_id: 'family-1-history-0',
    individual_skill_targets: [], slot: 'history',
    driving_question: 'Who was allowed to put chemicals in food — and what evidence finally forced a federal law?',
  }, {
    id: 'math-1', title: 'Compare ratios', track: 'APPLIED_MATHEMATICS',
    description: 'Use ratios in a new example.', emoji: '📐', priority: 0.9,
    source: 'zpd', mission_kind: 'skill_mission', success_criteria: [],
    sequence_policy: 'HARD', sequence_state: 'READY', prerequisite_readiness: 1,
    prerequisite_concept_ids: [], prerequisite_standard_ids: [], bridge_required: false,
    delivery_mode: 'INDIVIDUAL_SKILL', individual_skill_targets: [],
  }],
  family_investigation: undefined,
  family_investigations: undefined,
  individual_skills: [],
  individual_lessons: [{
    id: 'family-1-week-1:scene',
    investigation_id: 'family-1-week-1',
    investigation_title: 'Creek evidence',
    slot: 'science',
    lesson_id: 'scene',
    index: 1,
    count: 2,
    title: 'The crime scene',
    assignment: 'Walk the boundary and sketch what you see.',
    track: 'CREATION_SCIENCE',
  }],
  family_context: { household_id: 'family-1', shared_with_siblings: false, sibling_count: 0 },
  placement: { declared_level: '8', working_grade: '8', placement_required: false, subject_levels: {} },
  roadmap: { months: [] },
} as unknown as brain.LearningPlanResponse;

const savedExperience = {
  id: 'experience-1', status: 'ready', title: 'Creek evidence',
  track: 'CREATION_SCIENCE', blocks: [], metadata: {}, error_message: null,
  canonical_slug: 'creek-evidence',
} as brain.SavedExperience;

describe('durable Today and experience reopening', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    route.taskId = 'today-1';
    window.history.replaceState({}, '', '/');
    vi.mocked(unitApi).mockResolvedValue(null);
    vi.mocked(classroom.listUnitMaps).mockResolvedValue([]);
    vi.mocked(classroom.listClassrooms).mockResolvedValue([{ item_id: 'fresh-1', title: 'Matter and measurement', phase: 'ready' }]);
    vi.mocked(brain.peekLearningPlan).mockReturnValue(plan);
    vi.mocked(brain.getSavedTodayPlan).mockResolvedValue(plan);
    vi.mocked(brain.getLearningPlan).mockResolvedValue(plan);
    vi.mocked(brain.getRecentTranscript).mockResolvedValue([]);
    vi.mocked(brain.getSavedExperience).mockResolvedValue(savedExperience);
    vi.mocked(classroom.getClassroom).mockResolvedValue({phase:'ready',title:'Creek evidence',classroom: {blueprint: {} as never, scenes: []}});
  });

  it('loads only fresh classrooms, never the retired lesson planner', async () => {
    render(<TodayPage />);
    expect(await screen.findByRole('link', { name: 'Continue Matter and measurement' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Matter and measurement/ })).toHaveAttribute('href', '/dashboard/lesson/fresh-1');
    expect(screen.getByRole('link', { name: /Start exploring/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /marine biology family lab/i })).toHaveAttribute('href', '/dashboard/lesson/reference-estuary-salinity');
    expect(screen.queryByText('Creek evidence')).not.toBeInTheDocument();
    expect(screen.queryByText('The crime scene')).not.toBeInTheDocument();
    expect(brain.peekLearningPlan).not.toHaveBeenCalled();
    expect(brain.getSavedTodayPlan).not.toHaveBeenCalled();
    expect(brain.getLearningPlan).not.toHaveBeenCalled();
  });

  it('offers a sample and a new topic when there is no saved lesson', async () => {
    vi.mocked(classroom.listClassrooms).mockResolvedValue([]);
    render(<TodayPage />);
    expect(await screen.findByRole('link', { name: /try a sample lesson/i })).toHaveAttribute('href', '/dashboard/lesson/reference-estuary-salinity');
    expect(screen.getByRole('link', { name: /start exploring a new topic/i })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /continue your last lesson/i })).not.toBeInTheDocument();
  });

  it('opens a saved unit from Today even before a classroom is built', async () => {
    vi.mocked(classroom.listClassrooms).mockResolvedValue([]);
    vi.mocked(classroom.listUnitMaps).mockResolvedValue([{ item: 'new-assigned-energy', topic: 'Energy', count: 1 }]);
    render(<TodayPage />);
    expect(await screen.findByRole('link', { name: /Energy.*1 investigation/ })).toHaveAttribute('href', '/dashboard/lesson/new-assigned-energy');
    expect(classroom.prepareClassroom).not.toHaveBeenCalled();
    expect(brain.getLearningPlan).not.toHaveBeenCalled();
  });

  it('keeps saved classrooms available if units fail and retries only the unit index', async () => {
    vi.mocked(classroom.listUnitMaps).mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce([{ item: 'new-energy', topic: 'Energy', count: 3 }]);
    render(<TodayPage />);
    expect(await screen.findByRole('link', { name: 'Continue Matter and measurement' })).toBeInTheDocument();
    expect(await screen.findByText('Your saved units could not be loaded.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Try loading units again' }));
    expect(await screen.findByRole('link', { name: /Energy.*3 investigations/ })).toBeInTheDocument();
    expect(classroom.listClassrooms).toHaveBeenCalledTimes(1);
  });

  it('loads the saved unit instead of starting a new investigation', async () => {
    route.taskId = 'new-assigned-energy';
    vi.mocked(classroom.getClassroom).mockResolvedValue(null);
    vi.mocked(unitApi).mockResolvedValue({request: {topic: 'Energy'}});
    render(<CanonicalLessonPage />);
    expect(await screen.findByText('Saved unit: Energy')).toBeInTheDocument();
    expect(unitApi).toHaveBeenCalledWith('/new-assigned-energy');
    expect(classroom.prepareClassroom).not.toHaveBeenCalled();
  });

  it('returns to the unit when a saved lesson ID has no classroom yet', async () => {
    route.taskId = 'new-interrupted';
    window.history.replaceState({}, '', '/?unit=new-assigned-energy');
    vi.mocked(classroom.getClassroom).mockResolvedValue(null);
    render(<CanonicalLessonPage />);
    expect(await screen.findByRole('heading', {name: 'Your interactive lesson is not available yet'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Back to unit'})).toHaveAttribute('href', '/dashboard/lesson/new-assigned-energy');
    expect(screen.queryByLabelText('What are we exploring?')).not.toBeInTheDocument();
    expect(classroom.prepareClassroom).not.toHaveBeenCalled();
  });

  it('reopens a ready experience with zero build/author requests', async () => {
    const first = render(<CanonicalLessonPage />);
    await screen.findByText('Saved classroom: Creek evidence');
    first.unmount();

    render(<CanonicalLessonPage />);
    await screen.findByText('Saved classroom: Creek evidence');

    await waitFor(() => expect(classroom.getClassroom).toHaveBeenCalledTimes(2));
    expect(brain.buildExperience).not.toHaveBeenCalled();
    expect(classroom.prepareClassroom).not.toHaveBeenCalled();
  });
});
