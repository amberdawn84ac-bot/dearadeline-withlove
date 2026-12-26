"use client";

import { accountFetch } from '@/lib/account-session';
const BRAIN_URL = "";

export interface GenUICallbackResult {
  success: boolean;
  updated_mastery?: number;
  should_re_render?: boolean;
  scaffold_component?: string;
  scaffold_props?: Record<string, unknown>;
}

export async function fireGenUICallback(params: {
  studentId?: string;
  lessonId?: string;
  componentType: string;
  event: string;
  state: Record<string, unknown>;
  blockId?: string;
  conceptId?: string;
  track?: string;
}): Promise<GenUICallbackResult | null> {
  if (!params.studentId || !params.lessonId) return null;
  try {
    const res = await accountFetch(`${BRAIN_URL}/brain/genui/callback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({
        student_id: params.studentId,
        lesson_id: params.lessonId,
        component_type: params.componentType,
        event: params.event,
        state: params.state,
        block_id: params.blockId ?? null,
        concept_id: params.conceptId ?? null,
        track: params.track ?? null,
      }),
    });
    if (!res.ok) return null;
    const result = await res.json() as GenUICallbackResult;
    if (typeof window !== 'undefined' && params.event === 'onAnswer' && typeof params.state.isCorrect === 'boolean') {
      window.dispatchEvent(new CustomEvent('adeline:learning-evidence', {
        detail: {
          lessonId: params.lessonId,
          blockId: params.blockId,
          componentType: params.componentType,
          correct: params.state.isCorrect,
        },
      }));
    }
    return result;
  } catch {
    return null;
  }
}
