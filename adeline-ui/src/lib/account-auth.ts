'use client';

import { supabase } from '@/lib/supabase';
import { getActiveAccount, accountGeneration } from '@/lib/account-session';

// PIN learners authenticate with the HttpOnly cookie, not the parent's
// remembered Supabase session. Parent calls can use their matching fresh token.
export async function scopedBearerToken(): Promise<string | undefined> {
  const before = getActiveAccount();
  const started = accountGeneration();
  if (before === null || before?.role === 'STUDENT') return undefined;
  try {
    const { data } = await supabase.auth.getSession();
    const session = data.session;
    if (started !== accountGeneration()) throw new Error('Your active account changed.');
    if (before && session?.user?.id !== before.id) return undefined;
    return session?.access_token;
  } catch (error) {
    if (started !== accountGeneration()) throw error;
    return undefined;
  }
}
