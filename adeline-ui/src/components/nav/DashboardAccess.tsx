'use client';

import Link from 'next/link';
import { useStudent } from '@/lib/useStudent';

export function DashboardAccess() {
  const { sessionError, refresh } = useStudent();
  return <div className="rounded-2xl border border-[#d9cfbc] bg-[#fffdf7] p-6 text-[#183d32]" role="alert">
    {sessionError ? <>
      <p>We couldn’t load your account. Please try again.</p>
      <button type="button" className="mt-3 min-h-11 font-semibold underline" onClick={() => void refresh()}>Try again</button>
    </> : <>
      <p>Please sign in to open your dashboard.</p>
      <div className="mt-3 flex flex-wrap gap-5 font-semibold underline">
        <Link href="/login?parent=1">Parent sign-in</Link>
        <Link href="/login">Learner sign-in</Link>
      </div>
    </>}
  </div>;
}
