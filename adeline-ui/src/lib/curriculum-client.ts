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
