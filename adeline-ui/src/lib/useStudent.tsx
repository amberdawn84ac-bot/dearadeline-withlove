'use client';

import { createContext, useContext, useEffect, useRef, useState, ReactNode } from 'react';

import { supabase } from '@/lib/supabase';
import { clearStudentDataCaches } from '@/lib/brain-client';
import { ACCOUNT_CHANGE_KEY, getActiveAccount, setActiveAccount, withAuthSessionLock } from '@/lib/account-session';

interface ParentProfile { id: string; name: string }

interface StudentProfile {
  id: string;
  name: string;
  gradeLevel: string;
  interests: string[];
  learningStyle: string | null;
  state: string | null;
  onboardingComplete: boolean;
}

interface StudentContextValue {
  parent: ParentProfile | null;
  sessionError: boolean;
  student: StudentProfile | null;
  loading: boolean;
  checking: boolean;
  refresh: () => Promise<void>;
}

const StudentContext = createContext<StudentContextValue>({
  parent: null,
  sessionError: false,
  student: null,
  loading: true,
  checking: false,
  refresh: async () => undefined,
});

export function StudentProvider({ children }: { children: ReactNode }) {
  const [parent, setParent] = useState<ParentProfile | null>(null);
  const [sessionError, setSessionError] = useState(false);
  const attempt = useRef(0);
  const activeParent = useRef<string | null>(null);
  const [student, setStudent] = useState<StudentProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [checking, setChecking] = useState(false);

  async function loadStudent() {
    const current = ++attempt.current;
    setActiveAccount(null);
    clearStudentDataCaches();
    setLoading(true);
    setChecking(false);
    setSessionError(false);
    activeParent.current = null;
    setStudent(null);
    setParent(null);
    try {
      const response = await withAuthSessionLock(async () => {
        const token = await supabase.auth.getSession()
          .then(({ data }) => data.session?.access_token)
          .catch(() => undefined);
        if (attempt.current !== current) throw new Error('Identity request superseded');
        return fetch('/api/student-auth?dashboard=1', {
          headers: token ? { Authorization: 'Bearer ' + token } : {},
          method: 'GET', cache: 'no-store', credentials: 'same-origin',
        });
      });
      if (attempt.current !== current || response.status === 401) return;
      if (!response.ok) throw new Error('Dashboard identity unavailable');
      const data = await response.json();
      if (attempt.current !== current) return;
      if (data?.parent?.id) {
        setActiveAccount({ id: data.parent.id, role: 'PARENT' });
        activeParent.current = data.parent.id;
        setParent(data.parent);
        return;
      }
      if (!data?.user || !data?.student_id) throw new Error('Missing learner profile');
      setActiveAccount({ id: data.student_id, role: 'STUDENT' });
      setStudent({
        id: data.student_id,
        name: data.user.name ?? data.user.display_name ?? 'Student',
        gradeLevel: data.user.gradeLevel ?? data.user.grade_level ?? '8',
        interests: data.user.interests ?? [],
        learningStyle: data.user.learningStyle ?? null,
        state: data.user.state ?? null,
        onboardingComplete: data.user.onboardingComplete ?? true,
      });
    } catch {
      if (attempt.current === current) setSessionError(true);
    } finally {
      if (attempt.current === current) setLoading(false);
    }
  }

  useEffect(() => {
    void loadStudent();
    // Refresh the secure parent cookie without remounting an open lesson or
    // conversation. The server refuses to replace a different active account.
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (event !== 'TOKEN_REFRESHED' || !session || activeParent.current !== session.user.id) return;
      void withAuthSessionLock(async () => {
        if (activeParent.current !== session.user.id) return;
        return fetch('/api/student-auth?dashboard=1&refresh=1', {
        method: 'GET',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Authorization: 'Bearer ' + session.access_token },
        });
      }).catch(() => undefined);
    });
    const onStorage = (event: StorageEvent) => {
      if (event.key === ACCOUNT_CHANGE_KEY) void loadStudent();
    };
    // A restored page or a tab that was asleep might miss the storage event.
    // Hide the existing dashboard while verifying, without destroying its work
    // when the identity has not changed.
    const verifyVisibleAccount = async () => {
      const account = getActiveAccount();
      if (!account) return;
      const current = attempt.current;
      setChecking(true);
      try {
        const response = await fetch('/api/auth-session', { credentials: 'same-origin', cache: 'no-store' });
        const body = await response.json().catch(() => null);
        if (attempt.current !== current) return;
        if (!response.ok || body?.user_id !== account.id) void loadStudent();
      } catch {
        if (attempt.current === current) void loadStudent();
      } finally {
        if (attempt.current === current) setChecking(false);
      }
    };
    const onVisible = () => { if (document.visibilityState === 'visible') void verifyVisibleAccount(); };
    const onPageShow = (event: PageTransitionEvent) => { if (event.persisted) void verifyVisibleAccount(); };
    window.addEventListener('storage', onStorage);
    window.addEventListener('pageshow', onPageShow);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      attempt.current++; activeParent.current = null;
      setActiveAccount(undefined);
      clearStudentDataCaches();
      subscription.unsubscribe();
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('pageshow', onPageShow);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);

  return (
    <StudentContext.Provider value={{ student, parent, sessionError, loading, checking, refresh: loadStudent }}>
      {children}
    </StudentContext.Provider>
  );
}

export function useStudent() {
  return useContext(StudentContext);
}
