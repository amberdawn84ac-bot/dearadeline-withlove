'use client';
import { DashboardAccess } from '@/components/nav/DashboardAccess';
import { ParentUnits, UnitShelf } from '@/components/classroom/UnitBuilder';
import StudyGroup from '@/components/classroom/StudyGroup';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { useStudent } from '@/lib/useStudent';
import { ESTUARY_ITEM, listClassrooms } from '@/lib/classroom-client';

export default function ClassroomsPage() {
  const { student, parent, loading } = useStudent();
  const [items, setItems] = useState<Array<{item_id:string;title:string;phase:string}>>([]);
  const [error, setError] = useState('');
  const [newId, setNewId] = useState('');
  useEffect(() => { setNewId(`new-${crypto.randomUUID()}`); }, []);
  useEffect(() => {
    if (!student) return;
    let active = true;
    listClassrooms(student.id).then(rows => { if (active) setItems(rows); }).catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not load your explorations.'); });
    return () => { active = false; };
  }, [student]);
  if (loading) return <p>Opening your explorations…</p>;
  if (parent) return <div className="mx-auto max-w-5xl space-y-6 text-[#183d32]">
    <header className="flex flex-wrap items-center justify-between gap-4">
      <h1 className="text-4xl font-bold">Explore as a family</h1>
      <Link href="/dashboard/library" className="inline-flex min-h-11 items-center rounded-xl bg-[#183d32] px-4 text-sm font-semibold text-white">Browse curriculum</Link>
      <Link href="/dashboard/parent/resources" className="inline-flex min-h-11 items-center rounded-xl border border-[#b8c9b9] bg-[#fffdf7] px-4 text-sm font-semibold">Browse the Resource Vault</Link>
    </header>
    <ParentUnits key={parent.id} expanded />
    <Link href="/dashboard/parent" className="inline-flex min-h-11 items-center font-semibold underline underline-offset-4">Back to your family dashboard</Link>
  </div>;
  if (!student) return <DashboardAccess />;
  return <main className="mx-auto max-w-5xl space-y-7 text-[#183d32]">
    <header className="rounded-3xl bg-[#183d32] p-8 text-[#fff9ec]">
      <h1 className="text-4xl">Your explorations</h1>
      <Link href="/dashboard/journeys" className="mt-6 inline-block rounded-xl bg-[#d8b976] px-5 py-3 font-semibold text-[#183d32]">Build or continue a learning journey</Link>
      <Link href="/dashboard/library" className="mt-6 inline-block rounded-xl border border-[#d8b976] px-5 py-3 font-semibold">Browse curriculum</Link>
      {newId && <Link href={`/dashboard/lesson/${newId}`} className="mt-6 inline-block rounded-xl bg-[#d8b976] px-5 py-3 font-semibold text-[#183d32]">Start exploring</Link>}
      <Link href={`/dashboard/lesson/${ESTUARY_ITEM}`} className="mt-6 inline-block px-5 py-3 font-semibold underline underline-offset-4">Open the marine biology family lab</Link>
    </header>
    <UnitShelf key={student.id} student={student.id} />
    <StudyGroup  />
    {error && <p role="alert">{error}</p>}
    <div className="grid gap-5 sm:grid-cols-2">{items.map(item => <Link key={item.item_id} href={`/dashboard/lesson/${encodeURIComponent(item.item_id)}`} className="rounded-2xl border border-[#d9cfbc] bg-[#fffdf7] p-6">
      <h2 className="text-2xl">{item.title}</h2>
      <p className="mt-3 text-sm">{item.phase === 'ready' ? 'Continue exploring' : item.phase === 'planned' ? 'Review your plan' : item.phase === 'failed' ? 'Resume building' : 'Building…'}</p>
    </Link>)}</div>
    {!items.length && !error && <p>Your explorations will appear here.</p>}
  </main>;
}
