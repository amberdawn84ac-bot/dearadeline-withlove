import { accountFetch } from '@/lib/account-session';
import { clearStudentDataCaches } from '@/lib/brain-client';
import { scopedBearerToken } from '@/lib/account-auth';
const BASE = '/brain/curriculum';

async function request<T>(path: string, body?: unknown, method?: string): Promise<T> {
  const token = await scopedBearerToken();
  const response = await accountFetch(`${BASE}${path}`, {
    method: method ?? (body === undefined ? 'GET' : 'POST'),
    credentials: 'include', cache: 'no-store',
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!response.ok) throw new Error(`Could not save or load curriculum record (${response.status})`);
  return response.json();
}

export interface EvidenceAttempt {
  id: string; lessonId: string; canonicalSlug: string; canonicalRevision: string;
  kind: string; content: { text?: string; [key: string]: unknown }; parentAttemptId?: string;
  activity_evidence_urls?: string[];
}
export interface CurrentUnit {
  id: string; title: string; unitId: string; experienceId: string | null;
  canonicalTopic: string | null; track: string | null;
}
export const getFamilyUnit = (household: string) => request<{ current: CurrentUnit | null; upcoming: Array<{ id: string; title: string }> }>(`/households/${encodeURIComponent(household)}/unit`);
export const completeUnitExperience = (household: string, queue: string, experience: string) => request(`/households/${encodeURIComponent(household)}/units/${encodeURIComponent(queue)}/experiences/${encodeURIComponent(experience)}/complete`, {});
export const advanceFamilyUnit = (household: string, queue: string) => request(`/households/${encodeURIComponent(household)}/units/${encodeURIComponent(queue)}/advance`, {});
export const getEvidencePortfolio = (student: string) => request<{ attempts: EvidenceAttempt[]; evaluations: EvidenceEvaluation[]; assessments?: {attemptId:string;review:{findings:{skill_id:string;result:string;reasoning:string;next_step:string}[]}}[] }>(`/students/${encodeURIComponent(student)}/portfolio`);
export const saveEvidenceNote = (student: string, body: { canonical_slug: string; canonical_revision?: string; lesson_id: string; parent_attempt_id?: string; kind: 'note' | 'revision'; content: { text: string; label: string }; submission_key: string }) => request<EvidenceAttempt>(`/students/${encodeURIComponent(student)}/evidence`, body);
export interface StudentCharacter { name: string; identity: string; role_preferences: string[]; persistent_traits: string[]; visual_data: Record<string, unknown> }
export const saveStudentCharacter = (student: string, body: StudentCharacter) => request(`/students/${encodeURIComponent(student)}/character`, body, 'PUT');
export const getStudentCharacter = (student: string) => request<{ name: string; identity: string; rolePreferences: string[] | string; persistentTraits: string[] | string; visualData: Record<string, unknown> } | null>(`/students/${encodeURIComponent(student)}/character`);
export const enqueueFamilyUnit = (household: string, title: string, experiences: Array<{canonical_topic:string;track:string}>) => request(`/households/${encodeURIComponent(household)}/units`, {title,experiences});
export interface InvestigationSequence {
  title: string; shared_question: string;
  sessions: Array<{ title: string; objective: string; investigation: string; evidence_required: string; resource_hint: string; depends_on: number[] }>;
  experiences: Array<{ canonical_topic: string; track: string }>;
}
export const planFamilyInvestigation = (household: string, topic: string, session_count: number, available_materials: string) => request<InvestigationSequence>(`/households/${encodeURIComponent(household)}/units/plan`, { topic, session_count, available_materials });
export interface EvidenceEvaluation { id:string;attemptId:string;skillId:string;result:string;reasoning:string;evaluatorId:string }
export const evaluateEvidence = async (student:string,attempt:string,skillId:string,result:'developing'|'demonstrated'|'secure',reasoning:string) => {
  const review = await request(`/students/${encodeURIComponent(student)}/evidence/${encodeURIComponent(attempt)}/evaluate`, {skill_id:skillId,result,reasoning});
  clearStudentDataCaches(student);
  window.dispatchEvent(new CustomEvent('adeline-evidence-reviewed', { detail: student }));
  return review;
};

export interface TimelineCard {id:string;dateStart:string;dateEnd?:string;claim:string;studentName:string;uncertainty:string;sources:Array<{url?:string}>;omittedPerspectives:string[]}
export const getFamilyTimeline = (household:string) => request<TimelineCard[]>(`/households/${encodeURIComponent(household)}/timeline`);
export const saveTimelineCard = (student:string,attempt:EvidenceAttempt,card:{date_start:string;date_end?:string;claim:string;sources:Array<{url:string}>;omitted_perspectives:string[];uncertainty:string}) => request(`/students/${encodeURIComponent(student)}/evidence`, {canonical_slug:attempt.canonicalSlug,canonical_revision:attempt.canonicalRevision,lesson_id:attempt.lessonId,parent_attempt_id:attempt.id,kind:'timeline',content:card,submission_key:crypto.randomUUID()});



export type LibraryEntry = {
  id: string; title: string; description: string; kind: 'standard' | 'concept';
  track: import('./classroom-client').ClassroomTrack; subject: string; chapter: string;
  grade: number | null; grade_label: string; review_status: string;
  source_title: string; source_url: string; source_version: string; item_id: string;
  progress?: string; missing_foundations?: number;
  saved_lesson?: {item_id: string; phase: 'ready' | 'planned' | 'building' | 'failed'} | null;
};
export type LibraryTrack = {id:string;title:string;count:number;chapters:{title:string;count:number}[]};
export type LibraryPage = {tracks:LibraryTrack[];catalog_count:number;match_count:number;page:number;page_size:number;items:LibraryEntry[]};
export type LibraryFilters = {grade:string;q:string;track:string;chapter:string;page:number};
export function browseCurriculumLibrary(filters:LibraryFilters, student?:string) {
  const query = new URLSearchParams();
  if (filters.grade !== '') query.set('grade', filters.grade);
  if (filters.q.trim()) query.set('q', filters.q.trim());
  if (filters.track) query.set('track', filters.track);
  if (filters.chapter) query.set('chapter', filters.chapter);
  query.set('page', String(filters.page));
  const path = student ? `/students/${encodeURIComponent(student)}/library` : '/library';
  return request<LibraryPage>(path + '?' + query.toString());
}
export const resolveLibraryTarget = (student:string,target:string) =>
  request<{item_id:string;request:import('./classroom-client').ClassroomRequest}>(
    `/students/${encodeURIComponent(student)}/library/target?target=${encodeURIComponent(target)}`
  );

export type CoverageCell = {
  grade:number;label:string;published:number;subskills:number;contextual:number;local:number;
  not_assignable:number;missing_source_metadata:number;no_allocated_objective:boolean;
};
export type CatalogCoverage = {
  tracks:{id:string;title:string;flexible_concepts:number;grades:CoverageCell[]}[];
  unallocated_or_unknown_track:Record<string,number>;nonterminal_containers:number;
  dangling_reviewed_edges:number;scope:string;
  source_baseline?: {available:boolean;expected:number;present:number;missing:number;allocation_differences:number;
    subjects:{subject:string;expected:number;present:number;missing:number;allocation_differences:number}[];
    present_status?: {nonterminal:number;invalid_allocation:number;not_assignable:number;
      assignable_missing_source_metadata:number;assignable_with_source_metadata:number};
    sample_present_status_ids?: {invalid_allocation:string[];not_assignable:string[];assignable_missing_source_metadata:string[]};
    sample_missing_ids:string[];sample_changed_ids:string[];scope:string;};
};
export const getCatalogCoverage = () => request<CatalogCoverage>('/library/coverage');
