'use client';

import { useEffect, useRef, useState } from 'react';
import UnitBuilder, { unitApi, type Unit } from './UnitBuilder';
import { TRACKS, type ClassroomTrack } from '@/lib/classroom-client';

type Learner = {
  name: string; grade: string | null; records_available: boolean; approved_credits: number | null;
  next: { id: string; title: string; status: string; due?: boolean }[];
  courses: { title: string; missing: string[]; ready: boolean }[];
  plan_date: string | null; credit_gaps: {bucket:string;remaining:number}[]; saved_priorities: {title:string|null;track:string|null}[];
};
type Snapshot = {
  week: string; enabled: boolean; stamp: string;
  source: { key: string; title: string; topic: string; track: string } | null;
  students: Learner[];
  saved: { item: string; topic: string; weekly: { stamp: string; source: string; parent_choice: boolean } }[];
};
const button = 'min-h-11 rounded-xl border border-[#b8c9b9] bg-white px-4 py-2 font-semibold text-sm text-[#183d32] disabled:opacity-50';
const primary = 'min-h-11 rounded-xl bg-[#183d32] px-4 py-2 font-semibold text-white disabled:opacity-50';

export default function WeeklyTeaching({suggestedDirection}:{suggestedDirection?:{text:string;revision:number}}={}) {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [open, setOpen] = useState<{ item: string; unit: Unit }>();
  const [direction, setDirection] = useState('');
  const [track, setTrack] = useState<ClassroomTrack>('CREATION_SCIENCE');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [reload, refresh] = useState(0);
  const inFlight = useRef(false);

  useEffect(() => {
    if (suggestedDirection) { setOpen(undefined); setDirection(suggestedDirection.text.slice(0,500)); }
  }, [suggestedDirection]);

  useEffect(() => {
    let live = true;
    void unitApi<Snapshot>('/weekly/context', undefined, 'GET', true)
      .then(data => { if (live) { setSnapshot(data); setError(''); } })
      .catch(e => { if (live) setError(e instanceof Error ? e.message : 'Weekly priorities unavailable.'); });
    return () => { live = false; };
  }, [reload]);

  useEffect(() => {
    function visible() { if (document.visibilityState === 'visible') refresh(n => n + 1); }
    document.addEventListener('visibilitychange', visible);
    return () => document.removeEventListener('visibilitychange', visible);
  }, []);

  async function run(work: () => Promise<void>) {
    if (inFlight.current) return;
    inFlight.current = true; setBusy(true); setError('');
    try { await work(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to prepare the week. Saved work is unchanged.'); }
    finally { inFlight.current = false; setBusy(false); }
  }
  function prepare(revise: boolean, chosenDirection = direction, chosenTrack = track) {
    void run(async () => {
      const pack = await unitApi<{ item: string; unit: Unit }>('/weekly/prepare',
        { direction: chosenDirection.trim(), track: chosenTrack, revise }, 'POST', true);
      setOpen(pack);
      refresh(n => n + 1);
    });
  }
  function load(item: string) {
    void run(async () => {
      const unit = await unitApi<Unit | null>('/' + encodeURIComponent(item), undefined, 'GET', true);
      if (!unit) throw Error('This pack is no longer available.');
      setOpen({ item, unit });
    });
  }
  function toggle(enabled: boolean) {
    void run(async () => {
      await unitApi('/weekly/settings', { enabled }, 'PUT', true);
      setSnapshot(old => old ? { ...old, enabled } : old);
    });
  }
  const validGrades = !!snapshot?.students.length && snapshot.students.every(s => !!s.grade);
  return <section id="weekly-family-teaching" className="scroll-mt-24 space-y-4 rounded-3xl border border-[#d9cfbc] bg-[#fffdf7] p-5 text-[#183d32] sm:p-7" aria-label="Weekly family teaching">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h2 className="font-serif text-3xl">Your teaching week</h2><p className="mt-1 text-sm">Four open-and-go family days, with readings, individual work and parent answer keys.</p></div>
      <button type="button" className={button} disabled={busy} onClick={() => refresh(n => n + 1)}>Refresh learning priorities</button>
    </div>
    {error && <p role="alert" className="rounded-xl bg-[#fff0de] p-3">{error}</p>}
    {!snapshot && !error && <p role="status">Checking the active investigation and each learner’s records…</p>}
    {snapshot && <>
      <p className="text-sm">Week beginning Sunday {snapshot.week} · {snapshot.source ? 'Current family investigation: ' + snapshot.source.title : 'No active family investigation is confirmed.'}</p>
      <label className="flex min-h-11 items-center gap-3 rounded-xl bg-[#e7efe5] p-3 text-sm">
        <input type="checkbox" checked={snapshot.enabled} disabled={busy} onChange={e => toggle(e.target.checked)}/>
        Prepare a fresh draft on Sunday mornings from the active family investigation. Existing packs and learner work will not be replaced.
      </label>
      <details className="rounded-xl border border-[#d9cfbc] p-3">
        <summary className="cursor-pointer font-semibold">Individual learning and graduation priorities</summary>
        <div className="grid gap-3 pt-3 sm:grid-cols-2">
          {snapshot.students.map((s,i) => <article key={i} className="rounded-xl bg-[#f5f7ec] p-3">
            <h3 className="font-semibold">{s.name} · {s.grade ? 'Grade '+s.grade : 'Working grade unknown'}</h3>
            {!s.records_available ? <p>Records unavailable; use a diagnostic rather than assuming progress.</p> : <>
              <p className="text-sm">{s.approved_credits} approved course credits</p>
              {s.next.length ? <ul className="list-disc pl-5 text-sm">{s.next.map(n => <li key={n.id}>{n.status==='developing'?'Reteach: ':n.due?'Review: ':'Check readiness: '}{n.title}</li>)}</ul> : <p className="text-sm">No verified next skill surfaced. Check understanding during the lesson.</p>}
              {s.courses.map((c,j) => <p key={j} className="text-sm">{c.title} · {c.ready?'Ready for parent review':c.missing.length+' missing course skills'}</p>)}
              {s.credit_gaps.length>0&&<p className="text-xs">Saved graduation plan ({s.plan_date||'date unavailable'}): {s.credit_gaps.map(g=>g.bucket+' '+g.remaining+' remaining').join(' · ')}</p>}
              {s.saved_priorities.length>0&&<p className="text-xs">Saved plan topics: {s.saved_priorities.map(p=>p.title).filter(Boolean).join(' · ')}</p>}
            </>}
          </article>)}
        </div>
        <p className="mt-2 text-xs">Credit and readiness are read from the existing academic record. The weekly pack does not award credit.</p>
      </details>
      {!open && <>
        {snapshot.saved.map(s => <div key={s.item} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#d9cfbc] p-3">
          <div><p className="font-semibold">{s.topic}</p>{s.weekly.stamp !== snapshot.stamp && <p className="text-sm">Learning context changed since preparation. Review priorities or create a revised draft.</p>}</div>
          <button type="button" className={button} disabled={busy} onClick={() => load(s.item)}>Open prepared lessons</button>
        </div>)}
        <label className="block text-sm font-semibold">Optional change of direction
          <input className="mt-1 w-full rounded-xl border border-[#d9cfbc] bg-white p-3 font-normal" value={direction} maxLength={500} onChange={e => setDirection(e.target.value)} placeholder="Leave blank to continue the active family investigation"/>
        </label>
        {direction.trim() && <label className="block text-sm">Starting track<select className="mt-1 w-full rounded-xl border p-3" value={track} onChange={e=>setTrack(e.target.value as ClassroomTrack)}>{Object.entries(TRACKS).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>}
        {!validGrades && <p className="text-sm">Set each learner’s working grade before preparing the week.</p>}
        <div className="flex flex-wrap gap-2">
          <button className={primary} type="button" disabled={busy||!validGrades||(!direction.trim()&&!snapshot.source)} onClick={() => prepare(false)}>{busy?'Preparing…':'Prepare this week'}</button>
          {!!snapshot.saved.length && <button className={button} type="button" disabled={busy||!validGrades||(!direction.trim()&&!snapshot.source)} onClick={() => prepare(true)}>Create revised draft</button>}
          <button className={button} type="button" disabled={busy||!validGrades} onClick={() => prepare(false,'Energy, heat & survival','CREATION_SCIENCE')}>Open energy &amp; winter investigation</button>
        </div>
      </>}
    </>}
    {busy && <p role="status">Preparing or opening your plan. This may take a moment.</p>}
    {open && <><button type="button" className={button} onClick={() => { setOpen(undefined); refresh(n=>n+1); }}>Back to weekly plans</button><UnitBuilder key={open.item} family initial={open.unit} item={open.item} student="" /></>}
  </section>;
}
