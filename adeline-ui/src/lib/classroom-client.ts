import { accountFetch } from '@/lib/account-session';
import { clearStudentDataCaches } from './brain-client';

export const TRACKS = {
  CREATION_SCIENCE: 'Science & Creation', HEALTH_NATUROPATHY: 'Health & Natural Medicine',
  HOMESTEADING: 'Land & Self-Sufficiency', GOVERNMENT_ECONOMICS: 'Civics & Economics',
  JUSTICE_CHANGEMAKING: 'Justice & Social Change', DISCIPLESHIP: 'Faith & Character',
  TRUTH_HISTORY: 'History & Truth', ENGLISH_LITERATURE: 'Language & Literature',
  APPLIED_MATHEMATICS: 'Real-World Mathematics', CREATIVE_ECONOMY: 'Creative Economy',
} as const;
export type ClassroomTrack = keyof typeof TRACKS;
export { ESTUARY_ITEM, ESTUARY_TITLE, ENERGY_ITEM, ENERGY_TITLE, FRACTION_ITEM, FRACTION_TITLE, CIRCUIT_ITEM, CIRCUIT_TITLE, EQUIVALENCE_ITEM, EQUIVALENCE_TITLE } from './reference-lessons';
export type LearnerContext = {
  version: 'learner-context-v1'; mode: 'individual' | 'family' | 'unspecified';
  declared_grades: string[]; working_grade?: string | null;
  supports: ('reading_support' | 'extra_time' | 'keyboard_input' | 'screen_reader')[];
  language: string; minutes?: number | null;
};
export type ClassroomRequest = { topic: string; track: ClassroomTrack; level: string; targets: string[]; materials: string; learning_need?: string; learner_context?: LearnerContext | null; action: 'plan' | 'build' };
export type SceneType = 'slide' | 'interactive' | 'quiz' | 'pbl';
type Variable = { label: string; unit: string; minimum: number; maximum: number; initial: number; step: number };
export type SceneMaterial = { id: string; kind: 'text' | 'link' | 'image'; evidence_scope?: 'link_metadata' | 'image_description' | 'illustrative_example'; evidence_purpose?: 'inspect_source' | 'metadata_evidence'; metadata_excerpt?: string | null; title: string; content?: string; url?: string; image_url?: string; attribution?: string; license_url?: string; supports?: string; source_claim_boundary?: string; resource_type?: string; creator_or_issuer?: string; source_date?: string; holding_institution?: string; source_identifier?: string; reviewed_excerpt?: { text: string; locator: string; rights_basis: string; reviewed_on: string; corroboration_url?: string } };
export type VisualElement = {
  id: string; type: 'text' | 'image' | 'shape' | 'line' | 'table' | 'formula' | 'chart' | 'layer_stack' | 'number_line' | 'fraction_area' | 'process' | 'timeline';
  text?: string; alt?: string; url?: string | null; labels?: string[]; values?: number[];
  headers?: string[]; rows?: string[][];
};
export type SceneVisual = { reading: string; elements: VisualElement[] };
export type Interaction = {
  kind: 'water_heating' | 'energy_ramp' | 'dc_circuit' | 'fraction_compare' | 'mass_balance' | 'diagram' | 'molecule_builder' | 'air_volume' | 'graph_compare' | 'sequence' | 'matching' | 'matter_properties';
  prediction_prompt: string; observation_prompt: string;
  nodes: { id: string; label: string; detail: string }[];
  edges: { source: string; target: string; label: string }[];
  formula: 'H2O' | 'CO2' | 'CH4';
  steps?: { id: string; label: string }[];
  choices?: { id: string; label: string }[];
  pairs?: { id: string; prompt: string }[];
  series_a?: number[]; series_b?: number[]; series_a_label?: string; series_b_label?: string;
  sample?: 'ice_cube' | 'liquid_water' | 'sealed_air' | 'dry_sand';
};
export type ActivityInputs = Record<string, number | string>;
export type ActivityWork = { stage: 'prediction' | 'observation'; prediction: string; inputs: ActivityInputs; trials: ActivityInputs[] };
export type SavedActivity = ActivityWork & { earlier_notes?: string; output?: Record<string, unknown>; results?: { inputs: ActivityInputs; output: Record<string, unknown> }[] };
export type ClassroomScene = {
  id: string; title: string; type: SceneType; content: string; key_points: string[];
  actions: { role_id: string; text: string; focus?: 'content' | 'activity' | 'task' | 'visual' | null; node_id?: string | null; kind?: 'speak' | 'focus' | 'annotate' | 'pause' | 'clear' | 'reveal'; target_id?: string | null; note?: string | null }[]; learner_task: string; success_criteria: string[];
  family_roles: Record<'elementary' | 'middle' | 'high_school', string>;
  question: { prompt: string; choices: { id: string; label: string }[] } | null;
  simulation: { model: 'proportional' | 'rectangle_area' | 'mixture_fraction'; x: Variable; y: Variable; output_label: string; output_unit: string; explanation: string; prediction_prompt: string; observation_prompt: string } | null;
  interaction?: Interaction | null;
  visual?: SceneVisual | null;
  worked_example?: string | null;
  portfolio_title?: string | null;
  response_required?: boolean;
  sorting?: { instruction: string; categories: { id: string; label: string }[]; items: { id: string; label: string }[] } | null;
  materials: string[]; steps: string[]; resources?: SceneMaterial[];
};
export type Blueprint = { title: string; understanding: string; essential_question: string; demonstration: string; integrated_tracks: ClassroomTrack[]; next_revisit: string; roster: { id: string; name: string; role: string; persona: string }[]; scenes?: { id: string; title: string; type: SceneType; objective: string; purpose?: string; review_targets?: string[]; portfolio_title?: string | null }[] };
export type LearningReview = { status: 'prediction' | 'reviewed' | 'needs_review' | 'unmapped'; message: string; findings: { skill_id: string; result: 'developing' | 'demonstrated' | 'needs_review'; reasoning: string; evidence_quote: string; next_step: string }[] };
export type Feedback = { submission_key?: string; assessment?: LearningReview; assessment_pending?: boolean; saved: boolean; review: string; correct?: boolean; items?: { item_id: string; correct: boolean; explanation: string }[] };
export type ClassroomPosition = { scene_id: string | null; revision: number };
export type DraftChannel = 'work' | 'question';
export type ClassroomDraftValue = { submission_key: string; base_submission_key: string | null; text: string; activity: ActivityWork | null };
export type ClassroomDraftSlot = { revision: number; value: ClassroomDraftValue | null };
export type ClassroomDrafts = Record<string, Partial<Record<DraftChannel, ClassroomDraftSlot>>>;
export type InstructionalContext = {
  revision: string; scope: 'targeted' | 'unmapped';
  targets: ReadinessItem[]; foundations: ReadinessItem[];
  unresolved_targets: string[]; additional_foundations: number; graph_incomplete: boolean;
};
export type ReadinessItem = { id: string; title: string; status: 'unknown' | 'developing' | 'demonstrated' | 'secure'; action: 'diagnose_then_teach' | 'reinforce' | 'reteach' | 'retrieve' | 'transfer' };
export type ClassroomState = { truth_policy_status?: 'current' | 'legacy' | 'reference'; instructional_context?: InstructionalContext; unbound_curriculum_targets?: {id:string;title:string}[]; id?: string; request?: ClassroomRequest; phase: 'planned' | 'building' | 'ready' | 'failed'; position?: ClassroomPosition; drafts_available?: boolean; title: string; built_scenes?: number; error?: string; retry_at?: number | null; plan?: Blueprint; classroom?: { blueprint: Blueprint; scenes: ClassroomScene[] }; responses?: Record<string, { text: string; feedback: Feedback; activity?: SavedActivity }>; dialogue?: Record<string, ClassroomTurn[]> };

export class ClassroomRequestError extends Error {
  constructor(message: string, readonly retryAt?: number, readonly status?: number) {
    super(message);
  }
}

async function request<T>(student: string, item: string, body?: unknown, suffix = ''): Promise<T> {
  // The active dashboard identity is determined by the verified HttpOnly
  // cookie. A previously signed-in parent's Supabase session must not
  // override a learner's cookie on a shared computer.
  const response = await accountFetch(`/brain/classroom/${encodeURIComponent(student)}/${encodeURIComponent(item)}${suffix}`, {
    method: body === undefined ? 'GET' : 'POST', credentials: 'include', cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    ...(suffix === '/drafts' && body !== undefined ? { keepalive: true } : {}),
  });
  if (response.status === 404 && body === undefined) return null as T;
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const retrySeconds = Number(response.headers.get('retry-after'));
    throw new ClassroomRequestError(
      typeof error.detail === 'string' ? error.detail : 'Your exploration could not be opened.',
      Number.isFinite(retrySeconds) && retrySeconds > 0 ? Date.now() + retrySeconds * 1000 : undefined,
      response.status,
    );
  }
  return response.json();
}
export const getClassroom = (student: string, item: string) => request<ClassroomState | null>(student, item);
export const saveClassroomPosition = (student: string, item: string, scene_id: string, revision: number) => request<ClassroomPosition>(student, item, { scene_id, revision }, '/position');
export async function getClassroomDrafts(student: string, item: string) {
  const drafts = await request<ClassroomDrafts | null>(student, item, undefined, '/drafts');
  if (!drafts) throw new ClassroomRequestError('Your drafts could not be recovered.');
  return drafts;
}
export const saveClassroomDraft = (student: string, item: string, scene_id: string, channel: DraftChannel, revision: number, value: ClassroomDraftValue | null) =>
  request<ClassroomDraftSlot>(student, item, { scene_id, channel, revision, value }, '/drafts');
export const prepareClassroom = (student: string, item: string, body: ClassroomRequest) => request<ClassroomState>(student, item, body);
const saveClassroomResponse = (student: string, item: string, scene_id: string, text: string, submission_key: string, activity?: ActivityWork, draft_revision?: number) => request<Feedback>(student, item, { scene_id, text, submission_key, ...(activity ? { activity } : {}), ...(draft_revision !== undefined ? { draft_revision } : {}) }, '/responses');
export type ClassroomTurn = { key: string; question: string; answer: string; teaching_move: string };
export const talkToClassroom = (student: string, item: string, scene_id: string, message: string, submission_key: string, draft_revision?: number) => request<ClassroomTurn>(student, item, { scene_id, message, submission_key, ...(draft_revision !== undefined ? { draft_revision } : {}) }, '/conversation');
export const listClassrooms = (student: string) => request<Array<{ item_id: string; title: string; phase: string }>>(student, '');

export type SavedUnitSummary = { item: string; topic: string; count: number };

// The unit-map proxy prefers an explicit Authorization header for parent tools.
// Student Today must use the active student cookie, never the parent's session.
export async function listUnitMaps(): Promise<SavedUnitSummary[]> {
  const response = await accountFetch('/brain/unit-maps', { credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) throw new ClassroomRequestError('Your saved units are temporarily unavailable.');
  const rows = await response.json();
  if (!Array.isArray(rows)) throw new ClassroomRequestError('Your saved units could not be loaded.');
  return rows;
}

export type SavedClassroomRecord = {
  id: string; item_id: string; scene_id: string; title: string; saved_at: string; text: string | null;
  review_status: 'reviewed' | 'needs_review' | 'unmapped' | null;
  review_message: string | null; next_steps: string[];
};

export async function listSavedClassroomWork(student: string): Promise<SavedClassroomRecord[]> {
  const rows = await request<SavedClassroomRecord[] | null>(student, 'records', undefined, '/saved-work');
  if (!rows) throw new ClassroomRequestError('Saved classroom work is temporarily unavailable.');
  return rows;
}

export const getSceneMaterials = (student: string, item: string, scene_id: string) => request<SceneMaterial[]>(student, item, { scene_id }, '/materials');

export async function reviewClassroomResponse(student: string, item: string, submission_key: string): Promise<LearningReview> {
  const result = await request<LearningReview>(student, item, { submission_key }, '/assessment');
  clearStudentDataCaches(student);
  return result;
}
export async function submitClassroomResponse(student: string, item: string, scene_id: string, text: string, submission_key: string, activity?: ActivityWork, draft_revision?: number): Promise<Feedback> {
  const feedback = await saveClassroomResponse(student, item, scene_id, text, submission_key, activity, draft_revision);
  clearStudentDataCaches(student);
  return feedback;
}

export type ScheduledReview = { item_id: string; title: string; action: 'reteach' | 'retrieve'; request: ClassroomRequest };
export async function listScheduledReviews(): Promise<ScheduledReview[]> {
  const response = await accountFetch('/brain/unit-maps/adaptive/reviews', { credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) throw new ClassroomRequestError('Your review queue is temporarily unavailable.');
  const rows = await response.json();
  if (!Array.isArray(rows)) throw new ClassroomRequestError('Your review queue could not be loaded.');
  return rows;
}

