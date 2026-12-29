'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { listScheduledReviews, type ScheduledReview } from '@/lib/classroom-client';

export default function ScheduledReviews() {
  const [rows, setRows] = useState<ScheduledReview[] | null>(null);
  const [error, setError] = useState(false);
  const [revision, retry] = useState(0);
  useEffect(() => {
    let active = true;
    setRows(null);
    setError(false);
    void (async () => {
      try {
        const cards = await listScheduledReviews();
        if (active) setRows(cards);
      } catch {
        if (active) setError(true);
      }
    })();
    return () => { active = false; };
  }, [revision]);
  if (rows?.length === 0 && !error) return null;
  return <section className="mt-7" aria-label="Your learning reviews">
    <h2 className="text-2xl text-[#183d32]">Revisit and remember</h2>
    {error ? <div role="alert"><p>Reviews could not be loaded.</p>
      <button className="min-h-11 underline" onClick={() => retry(x => x + 1)}>Try again</button>
    </div> : rows === null ? <p role="status">Checking your earlier work…</p> :
      <div className="mt-4 grid gap-4 sm:grid-cols-2">{rows.map(row =>
        <Link key={row.item_id} href={'/dashboard/lesson/' + encodeURIComponent(row.item_id)}
          className="rounded-2xl border border-[#d9cfbc] bg-[#fffdf7] p-5 text-[#183d32]">
          <h3 className="text-xl">{row.title}</h3>
          <p className="mt-2 text-sm">{row.action === 'reteach' ? 'Try a different explanation and a fresh task' : 'See what you remember and apply it somewhere new'}</p>
        </Link>)}</div>}
  </section>;
}
