'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { listSavedClassroomWork, type SavedClassroomRecord } from '@/lib/classroom-client';

type View = { rows: SavedClassroomRecord[] } | { error: true } | null;

export default function SavedClassroomWork({ studentId, parentView = false }: { studentId: string; parentView?: boolean }) {
  const [view, setView] = useState<View>(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    listSavedClassroomWork(studentId).then(rows => { if (active) setView({ rows }); })
      .catch(() => { if (active) setView({ error: true }); });
    return () => { active = false; };
  }, [studentId, retry]);

  return (
    <section id="saved-work" aria-labelledby="saved-work-title" className="rounded-2xl border border-[#e7dac3] bg-white p-5 text-[#2f4731]">
      <h2 id="saved-work-title" className="text-2xl font-bold">Saved classroom work</h2>
      <p className="mt-2 text-sm">Saved work and review results are listed here. Credits earned are tracked separately.</p>
      {!view && <p role="status" className="mt-4 text-sm">Loading saved work…</p>}
      {view && 'error' in view && <div className="mt-4"><p role="alert">Saved work couldn’t be loaded.</p><button type="button" className="min-h-11 font-semibold underline" onClick={() => { setView(null); setRetry(value => value + 1); }}>Try again</button></div>}
      {view && 'rows' in view && (view.rows.length ? (
        <ol className="mt-4 space-y-3">
          {view.rows.map(record => <li key={record.id} className="rounded-xl bg-[#f7f1e6] p-4">
            <details>
              <summary className="cursor-pointer font-bold">{record.title} <span className="ml-2 text-sm font-semibold">{record.review_status === 'reviewed' ? 'Reviewed' : record.review_status === 'unmapped' ? 'Saved · no target linked' : 'Saved for review'}</span></summary>
              <p className="mt-2 text-sm"><time dateTime={record.saved_at}>{new Date(record.saved_at).toLocaleDateString()}</time></p>
              {record.text && <p className="mt-2 whitespace-pre-wrap break-words text-sm">{record.text}</p>}
              {record.review_message && <p className="mt-2 text-sm">{record.review_message}</p>}
              {record.next_steps.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm">{record.next_steps.map((step, index) => <li key={index}>{step}</li>)}</ul>}
              {!parentView && <Link href={`/dashboard/lesson/${encodeURIComponent(record.item_id)}?scene=${encodeURIComponent(record.scene_id)}`} className="mt-2 inline-flex min-h-11 items-center font-bold underline">Open this part of the lesson</Link>}
            </details>
          </li>)}
        </ol>
      ) : <p className="mt-4 text-sm">No classroom responses have been saved yet.</p>)}
    </section>
  );
}
