'use client';

import { useEffect, useRef, useState } from 'react';
import { OSRHEDashboard } from '@/components/transcript/OSRHEDashboard';
import { downloadMasteryPortfolio, downloadOfficialTranscript } from '@/lib/brain-client';
import { accountGeneration } from '@/lib/account-session';

type RecordKind = 'transcript' | 'portfolio';

export default function ParentAcademicRecords({ studentId }: { studentId: string }) {
  // The parent dashboard mounts a fresh component per selected learner.
  // Keep the result of an in-flight export within that same selection and
  // verified account, including the time needed to read the PDF body.
  const active = useRef(true);
  const pending = useRef(false);
  const [downloading, setDownloading] = useState<RecordKind | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  async function download(kind: RecordKind) {
    if (!studentId || pending.current) return;
    pending.current = true;
    setDownloading(kind);
    setError('');
    const generation = accountGeneration();
    try {
      const blob = await (kind === 'transcript' ? downloadOfficialTranscript(studentId) : downloadMasteryPortfolio(studentId));
      if (!active.current || generation !== accountGeneration()) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      try {
        link.href = url;
        link.download = kind === 'transcript' ? 'official-transcript.pdf' : 'learning-portfolio.pdf';
        document.body.appendChild(link);
        link.click();
      } finally {
        link.remove();
        URL.revokeObjectURL(url);
      }
    } catch {
      if (active.current && generation === accountGeneration()) {
        setError(kind === 'transcript' ? 'The official transcript could not be downloaded. Try again.' : 'The learning portfolio could not be downloaded. Try again.');
      }
    } finally {
      pending.current = false;
      if (active.current && generation === accountGeneration()) setDownloading(null);
    }
  }

  return (
    <div className="mt-4 space-y-4">
      <OSRHEDashboard studentId={studentId} />
      <div className="flex flex-wrap gap-3">
        <button type="button" className="min-h-11 rounded-lg bg-[#2F4731] px-3 py-2 text-sm font-semibold text-white disabled:opacity-60" disabled={!studentId || downloading !== null} onClick={() => void download('transcript')}>
          {downloading === 'transcript' ? 'Downloading transcript…' : 'Download official transcript'}
        </button>
        <button type="button" className="min-h-11 rounded-lg border border-[#CFC1A8] bg-white px-3 py-2 text-sm font-semibold disabled:opacity-60" disabled={!studentId || downloading !== null} onClick={() => void download('portfolio')}>
          {downloading === 'portfolio' ? 'Downloading portfolio…' : 'Download learning portfolio'}
        </button>
      </div>
      {error && <p role="alert" className="text-sm text-[#9A3F4A]">{error}</p>}
    </div>
  );
}
