'use client';

import UnitBuilder, {makeUnit,unitApi,type Unit} from '@/components/classroom/UnitBuilder';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import ClassroomPlayer from '@/components/classroom/ClassroomPlayer';
import LearnerPreferences from '@/components/classroom/LearnerPreferences';
import ReadinessSummary from '@/components/classroom/ReadinessSummary';
import { getSavedTodayPlan, getLearningPlan } from '@/lib/brain-client';
import { ClassroomRequestError, getClassroom, prepareClassroom, listScheduledReviews, TRACKS, ClassroomRequest, ClassroomState, ClassroomTrack } from '@/lib/classroom-client';
import { REFERENCE_LESSONS } from '@/lib/reference-lessons';
import { useStudent } from '@/lib/useStudent';
import { resolveLibraryTarget } from '@/lib/curriculum-client';
import { selectPlannedTask } from './select-planned-task';

export function CanonicalExperiencePage({ view: _view = 'lesson' }: { view?: 'lesson' | 'space' }) {
  const { taskId } = useParams<{ taskId: string }>();
  const { student, loading } = useStudent();
  if (loading) return <p role="status" className="p-10">Opening your exploration…</p>;
  if (!student) return <p className="p-10">Please sign in to continue exploring.</p>;
  return <StudentExperience key={`${student.id}:${taskId}`} student={student} itemId={taskId} />;
}

function StudentExperience({ student, itemId }: { student: NonNullable<ReturnType<typeof useStudent>['student']>; itemId: string }) {
  const [unit,setUnit]=useState<Unit|null>(null);
  const [state, setState] = useState<ClassroomState | null>(null);
  const [request, setRequest] = useState<ClassroomRequest>({ topic: '', track: 'CREATION_SCIENCE', level: '', targets: [], materials: '', action: 'plan' });
  const [busy, setBusy] = useState(false);
  const [opening, setOpening] = useState(true);
  const [error, setError] = useState('');
  const [retryAt, setRetryAt] = useState(0);
  const retryTime = Math.max(retryAt, (state?.retry_at ?? 0) * 1000);
  const [clock, setClock] = useState(() => Date.now());
  const waitingToRetry = retryTime > clock;
  const reference = Object.prototype.hasOwnProperty.call(REFERENCE_LESSONS, itemId) ? REFERENCE_LESSONS[itemId] : undefined;
  const isReference = !!reference;
  const isLibrary = itemId.startsWith('library-');
  const isReview = itemId.startsWith('review-');
  useEffect(() => {
    if (!waitingToRetry) return;
    const timer = setTimeout(() => setClock(Date.now()), Math.max(0, retryTime - Date.now()) + 50);
    return () => clearTimeout(timer);
  }, [waitingToRetry, retryTime, clock]);
  useEffect(() => {
    if (!itemId) return;
    let active = true;
    setOpening(true); setError(''); setState(null); setRetryAt(0); setClock(Date.now());
    void (async () => {
      try {
        const saved = await getClassroom(student.id, itemId);
        if (!active) return;
        if (saved) { setState(saved); if (saved.request) setRequest(saved.request); return; }
        if (reference) {
          setRequest({ topic: reference.title, track: reference.track, level: reference.level, targets: [], materials: '', action: 'plan' });
          return;
        }
        if (isReview) {
          const selected = (await listScheduledReviews()).find(row => row.item_id === itemId);
          if (!active) return;
          if (!selected) throw new Error('This review is no longer in your learning queue. Return to Today to choose another review.');
          setRequest(selected.request);
          return;
        }
        if (isLibrary) {
          const target = new URLSearchParams(window.location.search).get('target');
          if (!target) throw new Error('Open an objective from the curriculum library.');
          const selected = await resolveLibraryTarget(student.id, target);
          if (!active) return;
          if (selected.item_id !== itemId) throw new Error('This curriculum link does not match the selected objective.');
          setRequest(selected.request);
          return;
        }
        setRequest(current => ({ ...current, level: student.gradeLevel ?? '' }));
        if (itemId.startsWith('new-')) {
          const existing=await unitApi<Unit|null>('/'+encodeURIComponent(itemId));
          if(!active)return;
          if(existing){setUnit(existing);return;}
          const query = new URLSearchParams(window.location.search);
          const topic = query.get('topic'); const target = query.get('target'); const track = query.get('track'); const workingLevel=query.get('level');
          if (topic && track && track in TRACKS) setRequest({ topic: topic.slice(0, 500), track: track as ClassroomTrack, level: (workingLevel||student.gradeLevel||'').slice(0,100), targets: target ? [target] : [], materials: '', action: 'plan' });
          return;
        }
        const plan = await getSavedTodayPlan(student.id) ?? await getLearningPlan(student.id, 12);
        const { selected, requiredStandardCodes } = selectPlannedTask(plan, decodeURIComponent(itemId));
        if (active && selected) setRequest({ topic: selected.title, track: selected.track as ClassroomTrack, level: selected.grade_band || student.gradeLevel || '', targets: requiredStandardCodes, materials: '', learning_need: selected.description?.slice(0, 2000), action: 'plan' });
      } catch (reason) { if (active) setError(reason instanceof Error ? reason.message : 'Could not open your exploration.'); }
      finally { if (active) setOpening(false); }
    })();
    return () => { active = false; };
  }, [student?.id, student?.gradeLevel, itemId, reference, isLibrary, isReview]);
  useEffect(() => {
    if (state?.phase !== 'building' || !student?.id) return;
    let active = true;
    const timer = setInterval(() => {
      void getClassroom(student.id, itemId).then(result => { if (active && result) setState(result); }).catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not check progress.'); });
    }, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [state?.phase, student?.id, itemId]);
  async function act(action: 'plan' | 'build') {
    if (!student || busy || waitingToRetry) return;
    setBusy(true); setError(''); setRetryAt(0); setClock(Date.now());
    try { setState(await prepareClassroom(student.id, itemId, { ...request, action })); }
    catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not prepare your exploration.');
      if (reason instanceof ClassroomRequestError && reason.retryAt) setRetryAt(reason.retryAt);
    }
    finally { setBusy(false); }
  }
  async function reviseWithCurrentPolicy() {
    if (busy || !state?.request) return;
    setBusy(true); setError('');
    try {
      const id='new-'+crypto.randomUUID();
      await prepareClassroom(student.id,id,{...state.request,action:'plan'});
      const query=new URLSearchParams({resume:itemId});
      const returnTo=new URLSearchParams(window.location.search).get('journeyReturn');
      if(returnTo && /^new-[a-zA-Z0-9-]{1,64}$/.test(returnTo))query.set('journeyReturn',returnTo);
      window.location.assign('/dashboard/lesson/'+encodeURIComponent(id)+'?'+query.toString());
    } catch(reason) {setError(reason instanceof Error?reason.message:'Could not prepare a revised copy. Your original is unchanged.');}
    finally {setBusy(false);}
  }
  const custom=itemId.startsWith('new-') && !request.targets.length;
  async function mapUnit(){
    setBusy(true); setError('');
    try{
      const id=state?'new-'+crypto.randomUUID():itemId;
      const created=await makeUnit(request,id);
      if(id===itemId)setUnit(created);
      else window.location.assign('/dashboard/lesson/'+id);
    }catch(e){setError(e instanceof Error?e.message:'Unable to map this unit.');}
    finally{setBusy(false);}
  }
  if (opening) return <p role="status" className="p-10">Opening your exploration…</p>;
  if(unit)return <UnitBuilder initial={unit} item={itemId} student={student.id}/>;
  const resume=new URLSearchParams(window.location.search).get('resume');
  const back=new URLSearchParams(window.location.search).get('unit');
  const journeyReturn=new URLSearchParams(window.location.search).get('journeyReturn');
  // A unit saves its lesson ID before contacting the authoring provider. If
  // planning was interrupted, reopening that ID must not start an unrelated map.
  if (!state && back && /^new-[a-zA-Z0-9-]+$/.test(back)) return <section className="mx-auto max-w-3xl rounded-3xl border border-[#d9cfbc] bg-[#fffdf7] p-7 text-[#183d32]">
    <h1 className="text-2xl">Your interactive lesson is not available yet</h1>
    {error && <p role="alert" className="mt-3">{error}</p>}
    <p className="mt-3">Return to your saved unit and choose Retry lesson planning. Your investigation and teaching guide are still there.</p>
    <Link className="mt-5 inline-block min-h-11 font-semibold underline" href={'/dashboard/lesson/'+encodeURIComponent(back)}>Back to unit</Link>
    <Link className="ml-5 inline-block min-h-11 underline" href="/dashboard">Today</Link>
  </section>;
  return <div className="min-w-0 max-w-full [overflow-wrap:anywhere] pb-12 text-[#183d32]">
    <Link href={isLibrary || reference?.library ? '/dashboard/library' : '/dashboard'} className="mb-6 inline-block font-semibold">{isLibrary || reference?.library ? '← Curriculum Library' : '← Today'}</Link>
    {journeyReturn&&/^new-[a-zA-Z0-9-]{1,64}$/.test(journeyReturn)&&<Link className="ml-5 underline" href={'/dashboard/lesson/'+encodeURIComponent(journeyReturn)}>Return to my learning journey</Link>}
    {resume&&/^[a-zA-Z0-9_-]+$/.test(resume)&&<Link className="ml-5 underline" href={'/dashboard/lesson/'+encodeURIComponent(resume)+(journeyReturn&&/^new-[a-zA-Z0-9-]{1,64}$/.test(journeyReturn)?'?journeyReturn='+encodeURIComponent(journeyReturn):'')}>Return to original lesson</Link>}
    {back && /^new-[a-zA-Z0-9-]+$/.test(back)&&<Link className="ml-5 underline" href={'/dashboard/lesson/'+back}>Back to unit</Link>}
    {error && <p role="alert" className="mb-5 rounded-xl bg-red-50 p-4 text-red-800">{error}</p>}
    {waitingToRetry && <p role="status" className="mb-5">You can try again after {new Date(retryTime).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}.</p>}
    {state?.truth_policy_status === 'legacy' && state.request && state.phase !== 'building' && <section aria-label="Updated instructional standard" className="mb-5 rounded-xl border border-[#c9bfa9] bg-[#fffdf7] p-4">
      <p className="font-semibold">This lesson was planned before the updated truth-first teaching standard.</p>
      <p className="mt-1 text-sm">Prepare an evidence-led revision with the same curriculum objective. Your original lesson and saved work will remain available. If you are editing work, save it before opening a revision.</p>
      <button type="button" className="mt-2 min-h-11 font-semibold underline" disabled={busy || waitingToRetry} onClick={()=>void reviseWithCurrentPolicy()}>{busy?'Preparing…':'Prepare revised lesson'}</button>
    </section>}
    {state?.phase === 'ready' && state.classroom ? <ClassroomPlayer key={`${student.id}:${itemId}`} state={state} studentId={student.id} itemId={itemId} grade={student.gradeLevel ?? '8'} /> : <section className="mx-auto max-w-3xl rounded-3xl border border-[#d9cfbc] bg-[#fffdf7] min-w-0 w-full p-4 sm:p-7 md:p-10">
      <p className="text-xs uppercase tracking-[.2em]">Dear Adeline</p><h1 className="mt-3 text-4xl">{reference?.title ?? ((isLibrary || isReview) ? request.topic || (isReview ? 'Review earlier work' : 'Curriculum lesson') : 'What do you want to explore or learn about?')}</h1>
      {!state && reference && <div className="mt-7 space-y-4">
        <p>{reference.description}</p>
        <button disabled={busy || waitingToRetry} onClick={() => void act('plan')} className="min-h-12 rounded-xl bg-[#183d32] px-5 py-3 font-semibold text-white disabled:opacity-50">{busy ? 'Opening…' : reference.family ? 'Open the family lab' : 'Open the visual lesson'}</button>
      </div>}
      {!state && isLibrary && !request.targets.length && <p role="alert">Return to the Curriculum Library to choose an available topic.</p>}
      {!state && !isReference && (!(isLibrary || isReview) || request.targets.length > 0) && <form onSubmit={e => { e.preventDefault(); if(custom)void mapUnit();else void act('plan'); }} className="mt-7 grid grid-cols-[minmax(0,1fr)] [&_input]:min-w-0 [&_select]:min-w-0 [&_textarea]:min-w-0 gap-5">
        <label className="grid gap-2 font-semibold">What are we exploring?<input required readOnly={isLibrary || isReview} minLength={3} maxLength={500} value={request.topic} onChange={e => setRequest(r => ({ ...r, topic: e.target.value }))} className="rounded-xl border border-[#c9bfa9] bg-white p-4 font-normal" placeholder="A question, a phenomenon, a skill, a career…" /></label>
        <label className="grid gap-2 font-semibold">Starting track<select disabled={isLibrary || isReview} value={request.track} onChange={e => setRequest(r => ({ ...r, track: e.target.value as ClassroomTrack }))} className="rounded-xl border border-[#c9bfa9] bg-white p-4 font-normal">{Object.entries(TRACKS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label className="grid gap-2 font-semibold">Learners (for example, grades 1, 6, 11)<input value={request.level} maxLength={100} onChange={e => setRequest(r => ({ ...r, level: e.target.value, learner_context: undefined }))} className="rounded-xl border border-[#c9bfa9] bg-white p-4 font-normal" /></label>
        <LearnerPreferences value={request.learner_context ?? undefined} onChange={context => setRequest(current => ({ ...current, learner_context: context }))} />
        <label className="grid gap-2 font-semibold">Materials we have<textarea rows={3} maxLength={2000} value={request.materials} onChange={e => setRequest(r => ({ ...r, materials: e.target.value }))} className="rounded-xl border border-[#c9bfa9] bg-white p-4 font-normal" placeholder="Optional: kitchen supplies, microscope, outdoor space…" /></label>
        <button disabled={busy || waitingToRetry} className="min-h-12 rounded-xl bg-[#183d32] p-4 font-semibold text-white disabled:opacity-50">{busy ? 'Adeline is planning…' : custom?'Map the full unit':isReview?'Plan this review':isLibrary?'Plan this lesson':'Plan our exploration'}</button>
        {custom&&<button type="button" className="underline min-h-11" disabled={busy||waitingToRetry||request.topic.trim().length<3} onClick={()=>void act('plan')}>Plan just one lesson</button>}
      </form>}
      {state?.plan && <div className="mt-7 space-y-5"><h2 className="text-2xl">{state.plan.title}</h2><p className="text-lg">{state.plan.essential_question}</p><p>{state.plan.understanding}</p><ol className="list-decimal space-y-3 pl-5">{state.plan.scenes?.map(scene => <li key={scene.id}><b>{scene.title}</b><p className="mt-1 text-sm leading-6">{scene.objective}</p></li>)}</ol><p><b>What they’ll show:</b> {state.plan.demonstration}</p></div>}
      {state?.plan && state.instructional_context && <ReadinessSummary context={state.instructional_context} />}
      {!!state?.unbound_curriculum_targets?.length && <details className="mt-4 rounded-xl border p-4">
        <summary className="font-semibold cursor-pointer">Objectives that need a separate demonstration</summary>
        <p className="mt-2 text-sm">This lesson is not claiming independent coverage of every selected objective.</p>
        <ul className="list-disc pl-5 mt-2">{state.unbound_curriculum_targets.map(t=><li key={t.id}>{t.title}</li>)}</ul>
      </details>}
      {custom&&state?.phase==='planned'&&<button className="mr-5 underline min-h-11" disabled={busy} onClick={()=>void mapUnit()}>Map this as a full unit</button>}
      {state?.phase === 'planned' && <button onClick={() => void act('build')} disabled={busy || waitingToRetry} className="mt-7 min-h-12 rounded-xl bg-[#183d32] px-6 py-3 text-white disabled:opacity-50">{busy ? 'Starting…' : 'Let’s explore'}</button>}
      {state?.phase === 'building' && <p role="status" className="mt-7 rounded-xl bg-[#f2ead7] p-5">Adeline is preparing your exploration. {state.built_scenes ?? 0} scenes saved. You can return to this page.</p>}
      {state?.phase === 'failed' && <div className="mt-7"><p role="alert">{state.error}</p><button onClick={() => void act('build')} disabled={busy || waitingToRetry} className="mt-4 rounded-xl bg-[#183d32] px-6 py-3 text-white disabled:opacity-50">Resume preparing</button></div>}
    </section>}
  </div>;
}
export default CanonicalExperiencePage;
