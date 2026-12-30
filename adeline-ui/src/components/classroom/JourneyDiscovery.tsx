'use client';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { makeUnit } from './UnitBuilder';
import { TRACKS, type ClassroomTrack } from '@/lib/classroom-client';
import { getActiveAccount } from '@/lib/account-session';

export default function JourneyDiscovery({studentId, grade, interests=[]}:{studentId:string;grade:string;interests?:string[]}) {
  const [topic,setTopic]=useState('');
  const [depth,setDepth]=useState('Comprehensive mastery');
  const [track,setTrack]=useState<ClassroomTrack>('CREATION_SCIENCE');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const inFlight=useRef(false);
  useEffect(()=>{const params=new URLSearchParams(window.location.search);const initial=params.get('topic');const selected=params.get('track');if(initial)setTopic(initial.slice(0,500));if(selected&&selected in TRACKS)setTrack(selected as ClassroomTrack);},[]);
  const suggestions=[...new Set([...interests.filter(Boolean).slice(0,3),'How does energy work?','Learn to run a horse ranch','Design a video game','How do airplanes fly?'])].slice(0,6);
  async function create() {
    if(inFlight.current || topic.trim().length<3 || !grade.trim()) return;
    inFlight.current=true;setBusy(true);setError('');
    try {
      if(getActiveAccount()?.id!==studentId) throw Error('Your learner session changed. Sign in again.');
      const item='new-'+crypto.randomUUID();
      await makeUnit({topic:topic.trim(),track,level:grade,targets:[],materials:'',action:'plan'},item,false,{depth,studentId});
      if(getActiveAccount()?.id===studentId) window.location.assign('/dashboard/lesson/'+encodeURIComponent(item));
    } catch(e) {setError(e instanceof Error?e.message:'Your journey could not be mapped. Try again.');}
    finally {inFlight.current=false;setBusy(false);}
  }
  return <section aria-label="Discover a learning journey" className="rounded-3xl bg-[#183d32] p-5 text-[#fff9ec] sm:p-8">
    <p className="text-sm font-semibold text-[#e5c989]">Discover</p>
    <h2 className="mt-2 font-serif text-3xl sm:text-4xl">What are you curious about today?</h2>
    <form className="mt-5 space-y-4" onSubmit={e=>{e.preventDefault();void create();}}>
      <label className="block text-sm font-semibold" htmlFor="journey-topic">A question, topic, project or dream</label>
      <textarea id="journey-topic" className="min-h-28 w-full rounded-2xl bg-[#fffdf7] p-4 text-lg text-[#183d32]" value={topic} maxLength={500} onChange={e=>setTopic(e.target.value)} placeholder="I want to learn how…" disabled={busy}/>
      <div className="flex flex-wrap gap-2">{suggestions.map(s=><button key={s} type="button" disabled={busy} onClick={()=>setTopic(s.slice(0,500))} className="rounded-full border border-[#d8b976] px-3 py-2 text-sm hover:bg-[#315d46]">{s}</button>)}</div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">How far do you want to go?
          <select value={depth} onChange={e=>setDepth(e.target.value)} disabled={busy} className="min-h-11 rounded-xl bg-[#fffdf7] p-3 text-[#183d32]">
            {['Quick introduction','Individual investigation','One week','Four weeks','Semester','Comprehensive mastery'].map(d=><option key={d}>{d}</option>)}
          </select>
        </label>
        <details className="rounded-xl border border-[#d8b976] p-3"><summary className="cursor-pointer">Optional starting perspective</summary>
          <select aria-label="Starting curriculum perspective" className="mt-2 w-full rounded-xl bg-[#fffdf7] p-2 text-[#183d32]" value={track} disabled={busy} onChange={e=>setTrack(e.target.value as ClassroomTrack)}>
            {Object.entries(TRACKS).map(([k,v])=><option key={k} value={k}>{v}</option>)}
          </select><p className="mt-2 text-xs">Adeline still looks across all ten tracks for meaningful connections.</p>
        </details>
      </div>
      {!grade.trim()&&<p role="alert">Set your working grade in your profile before creating a journey.</p>}
      <button type="submit" disabled={busy||topic.trim().length<3||!grade.trim()} className="min-h-12 rounded-xl bg-[#d8b976] px-6 font-semibold text-[#183d32] disabled:opacity-50">{busy?'Mapping your discoveries…':'Build my learning journey'}</button>
      {busy&&<p role="status">Creating the topic map and saving it. Lessons are created only as you choose them.</p>}
      {error&&<p role="alert" className="rounded-xl bg-[#fff9ec] p-3 text-[#71331d]">{error}</p>}
    </form>
    <Link href="/dashboard/journeys" className="mt-5 inline-flex min-h-11 items-center underline underline-offset-4">My learning journeys →</Link>
  </section>;
}
