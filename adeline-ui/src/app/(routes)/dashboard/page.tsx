'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { redirect } from 'next/navigation';
import { DashboardAccess } from '@/components/nav/DashboardAccess';
import { useStudent } from '@/lib/useStudent';
import { ESTUARY_ITEM, listClassrooms, listUnitMaps, type SavedUnitSummary } from '@/lib/classroom-client';
import JourneyDiscovery from '@/components/classroom/JourneyDiscovery';
import ScheduledReviews from '@/components/classroom/ScheduledReviews';
import { AdelineConversationCard } from '@/components/AdelineConversationCard';
import styles from '@/components/nav/sites-dashboard.module.css';

function SavedUnits() {
  const [units, setUnits] = useState<SavedUnitSummary[] | null>(null);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setError(false);
    setUnits(null);
    listUnitMaps().then((rows) => { if (active) setUnits(rows); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [retry]);

  if (units?.length === 0 && !error) return null;
  return <section className="mt-7" aria-label="Your saved units">
    <h2 className="text-2xl text-[#183d32]">Your saved units</h2>
    {error ? <div className="mt-4" role="alert">
      <p className={styles.error}>Your saved units could not be loaded.</p>
      <button type="button" className="min-h-11 underline text-[#183d32]" onClick={() => setRetry(value => value + 1)}>Try loading units again</button>
    </div> : units === null ? <p className="mt-4" role="status">Checking for saved units…</p> :
      <div className="mt-4 grid gap-4 sm:grid-cols-2">{units.map(unit =>
        <Link key={unit.item} href={`/dashboard/lesson/${encodeURIComponent(unit.item)}`} className="rounded-2xl border border-[#d9cfbc] bg-[#fffdf7] p-5 text-[#183d32]">
          <h3 className="text-xl">{unit.topic}</h3>
          <p className="mt-2 text-sm">{unit.count} {unit.count === 1 ? 'investigation' : 'investigations'} · Open unit</p>
        </Link>
      )}</div>}
  </section>;
}

export default function TodayPage() {
  const { student, parent, loading } = useStudent();
  const [items, setItems] = useState<Array<{ item_id: string; title: string; phase: string }>>([]);
  const [error, setError] = useState('');
  const [loadedFor, setLoadedFor] = useState('');
  const [newId, setNewId] = useState('');
  useEffect(() => { setNewId(`new-${crypto.randomUUID()}`); }, []);
  useEffect(() => {
    if (!student?.id) return;
    let active = true;
    setItems([]);
    setError('');
    listClassrooms(student.id).then((rows) => { if (active) { setItems(rows ?? []); setLoadedFor(student.id); } })
      .catch((reason) => { if (active) { setError(reason instanceof Error ? reason.message : 'Could not load your explorations.'); setLoadedFor(student.id); } });
    return () => { active = false; };
  }, [student?.id]);

  if (loading) return <div className={styles.loading}>Opening your learning day…</div>;
  if (parent) return redirect('/dashboard/parent');
  if (!student) return <DashboardAccess />;

  const recordsLoaded = loadedFor === student.id;
  const currentItems = recordsLoaded ? items : [];
  const resume = currentItems.find((item) => item.phase === 'ready');
  const sampleHref = `/dashboard/lesson/${ESTUARY_ITEM}`;
  const startHref = newId ? `/dashboard/lesson/${newId}` : null;

  return <div className={styles.todayWorkspace}>
    <header className={styles.todayTitle}><h1>Today</h1></header>
    <div className="mt-7"><JourneyDiscovery key={student.id} studentId={student.id} grade={student.gradeLevel} interests={student.interests}/></div>
    <section className="mt-7 rounded-3xl bg-[#183d32] p-7 text-[#fff9ec]" aria-label="Start exploring">
      <h2 className="text-3xl">{resume ? 'Continue your last lesson' : 'What do you want to explore or learn about?'}</h2>
      {!resume && <p className="mt-3">Try a real investigation or pick something you are curious about. What makes bread rise? How do horses communicate?</p>}
      {!recordsLoaded && <p className="mt-3" role="status">Checking for a lesson to continue…</p>}
      {resume && <Link href={`/dashboard/lesson/${encodeURIComponent(resume.item_id)}`} className="mt-5 inline-flex min-h-11 items-center rounded-xl bg-[#d8b976] px-5 py-3 font-semibold text-[#183d32]">Continue {resume.title}</Link>}
      {recordsLoaded && !resume && <Link href={sampleHref} className="mt-5 inline-flex min-h-11 items-center rounded-xl bg-[#d8b976] px-5 py-3 font-semibold text-[#183d32]">Try a sample lesson: the marine biology family lab</Link>}
      {startHref && <Link href={startHref} className="mt-5 inline-block px-5 py-3 font-semibold underline underline-offset-4">Start exploring a new topic →</Link>}
      {resume && resume.item_id !== ESTUARY_ITEM && <Link href={sampleHref} className="mt-5 inline-block px-5 py-3 font-semibold underline underline-offset-4">Open the marine biology family lab</Link>}
    </section>
    <ScheduledReviews key={student.id} />
    <SavedUnits key={student.id} />
    <div className="mt-7"><AdelineConversationCard studentId={student.id} gradeLevel={student.gradeLevel ?? '8'} heightClass="h-[440px]" label="Talk with Adeline" /></div>
    <section className="mt-7" aria-label="Your explorations">
      <h2 className="text-2xl text-[#183d32]">Recent explorations</h2>
      {recordsLoaded && error && <p role="alert" className={styles.error}>{error}</p>}
      <div className="mt-4 grid gap-4 sm:grid-cols-2">{currentItems.filter(item => item.item_id !== resume?.item_id).slice(0, 4).map((item) => <Link key={item.item_id} href={`/dashboard/lesson/${encodeURIComponent(item.item_id)}`} className="rounded-2xl border border-[#d9cfbc] bg-[#fffdf7] p-5 text-[#183d32]">
        <h3 className="text-xl">{item.title}</h3>
        <p className="mt-2 text-sm">{item.phase === 'ready' ? 'Continue exploring' : item.phase === 'planned' ? 'Review your plan' : item.phase === 'failed' ? 'Resume building' : 'Lesson is still building'}</p>
      </Link>)}</div>
    </section>
    <p className={styles.planFootnote}><Link href="/dashboard/explore">See all explorations →</Link>{' · '}<Link href="/dashboard/portfolio#saved-work">Your saved work →</Link></p>
  </div>;
}
