'use client';

import Link from 'next/link';
import { useStudent } from '@/lib/useStudent';
import { AppSidebar } from './AppSidebar';

// Private pages never mount before the account has been verified. The key
// discards all page-local state when a different household identity arrives.
export function AccountBoundary({ children }: { children: React.ReactNode }) {
  const { parent, student, loading, checking, sessionError, refresh } = useStudent();
  const key = parent ? 'parent:' + parent.id : student ? 'student:' + student.id : null;
  if (loading) return <main className="p-8" role="status">Verifying your account…</main>;
  if (!key) return <main className="p-8 space-y-3">
    <p role="alert">{sessionError ? 'We could not verify your account. Please try again.' : 'Sign in to open your dashboard.'}</p>
    {sessionError ? <button type="button" onClick={() => void refresh()}>Try again</button> :
      <div className="flex gap-4"><Link href="/login">Learner sign-in</Link><Link href="/login?parent=1">Parent sign-in</Link></div>}
  </main>;
  return <>
    {checking && <main role="status" className="p-8">Verifying your account…</main>}
    <div key={key} hidden={checking}><AppSidebar>{children}</AppSidebar></div>
  </>;
}
