'use client';

import { createContext, useContext, useEffect, useRef, useState, ReactNode } from 'react';

import { supabase } from '@/lib/supabase';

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
  refresh: () => Promise<void>;
}

const StudentContext = createContext<StudentContextValue>({
  parent: null,
  sessionError: false,
  student: null,
  loading: true,
  refresh: async () => undefined,
});

export function StudentProvider({ children }: { children: ReactNode }) {
  const [parent, setParent] = useState<ParentProfile | null>(null);
  const [sessionError, setSessionError] = useState(false);
  const attempt = useRef(0);
  const [student, setStudent] = useState<StudentProfile | null>(null);
  const [loading, setLoading] = useState(true);

  async function loadStudent() {
    const current = ++attempt.current;
    setLoading(true);
    setSessionError(false);
    setStudent(null);
    setParent(null);
    try {
      const token = await supabase.auth.getSession()
        .then(({ data }) => data.session?.access_token)
        .catch(() => undefined);
      if (attempt.current !== current) return;
      const response = await fetch('/api/student-auth?dashboard=1', {
        headers: token ? { Authorization: 'Bearer ' + token } : {},
        method: 'GET',
        cache: 'no-store',
        credentials: 'same-origin',
      });
      if (attempt.current !== current || response.status === 401) return;
      if (!response.ok) throw new Error('Dashboard identity unavailable');
      const data = await response.json();
      if (attempt.current !== current) return;
      if (data?.parent?.id) {
        setParent(data.parent);
        return;
      }
      if (!data?.user || !data?.student_id) throw new Error('Missing learner profile');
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
    return () => { attempt.current++; };
  }, []);

  return (
    <StudentContext.Provider value={{ student, parent, sessionError, loading, refresh: loadStudent }}>
      {children}
    </StudentContext.Provider>
  );
}

export function useStudent() {
  return useContext(StudentContext);
}
