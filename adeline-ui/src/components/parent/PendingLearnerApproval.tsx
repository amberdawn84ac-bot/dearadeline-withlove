'use client';

import { useState, type FormEvent } from 'react';
import { reapproveLinkedStudent } from '@/lib/parent-client';

export function PendingLearnerApproval({
  studentId, studentName, onApproved,
}: { studentId: string; studentName: string; onApproved: () => Promise<void> | void }) {
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function approve(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !confirmed) return;
    setBusy(true);
    setError(null);
    try {
      await reapproveLinkedStudent(studentId, confirmed);
      await onApproved();
    } catch {
      setError('Approval could not be saved or refreshed. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="rounded-[24px] border border-[#D8C9B2] bg-[#FFFDF7] p-5 text-[#2F4731]">
      <p className="text-xs font-black uppercase tracking-[.12em] text-[#9A3F4A]">Parent approval needed</p>
      <h3 className="mt-2 text-2xl font-bold">{studentName}</h3>
      <p className="mt-2 text-sm leading-6">Learning access is paused. If you are this learner’s parent or legal guardian, you can approve the existing account here without recreating it. Their learning history stays intact.</p>
      <form className="mt-4 space-y-3" onSubmit={approve}>
        <label className="flex items-start gap-3 rounded-xl border border-[#D8C9B2] p-3 text-sm leading-5">
          <input type="checkbox" required checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} className="mt-0.5 h-5 w-5 shrink-0 accent-[#BD6809]" />
          <span>I am this learner’s parent or legal guardian, have read the <a href="/privacy" target="_blank" rel="noreferrer" className="font-bold text-[#9A3F4A] underline">Children’s Privacy Notice</a>, and consent to Dear Adeline collecting and using their information to provide the learning service.</span>
        </label>
        {error && <p role="alert" className="text-sm text-[#9A3F4A]">{error}</p>}
        <button type="submit" disabled={!confirmed || busy} className="min-h-11 w-full rounded-xl bg-[#2F4731] px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50">
          {busy ? 'Saving approval…' : 'Approve existing learner'}
        </button>
      </form>
    </article>
  );
}
