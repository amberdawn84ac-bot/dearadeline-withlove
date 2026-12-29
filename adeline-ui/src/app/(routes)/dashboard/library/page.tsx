'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import CatalogCoverage from '@/components/curriculum/CatalogCoverage';
import { BookOpen, ChevronDown, ChevronLeft, ChevronRight, Search, Compass } from 'lucide-react';
import { DashboardAccess } from '@/components/nav/DashboardAccess';
import { useStudent } from '@/lib/useStudent';
import { browseCurriculumLibrary, type LibraryEntry, type LibraryFilters, type LibraryPage } from '@/lib/curriculum-client';
import { TRACKS } from '@/lib/classroom-client';
import { REFERENCE_LESSONS } from '@/lib/reference-lessons';

const initial: LibraryFilters = {grade:'',q:'',track:'',chapter:'',page:1};
const grades = [{value:'',label:'All grades'}, {value:'-1',label:'Pre-K'}, {value:'0',label:'Kindergarten'},
  ...Array.from({length:12}, (_,index)=>({value:String(index+1),label:'Grade '+(index+1)}))];
const chapterStyles='min-h-11 rounded-lg px-3 py-2 text-left text-sm leading-5 transition-colors';

function label(entry: LibraryEntry) {
  return entry.review_status === 'VERIFIED_IDENTITY' ? 'Published curriculum objective' :
    entry.review_status === 'VERIFIED_SUBSKILL' ? 'Local curriculum subskill' : 'Dear Adeline curriculum';
}

function EntryCard({entry, learner}:{entry:LibraryEntry;learner:boolean}) {
  const existing = entry.saved_lesson;
  const href = existing
    ? '/dashboard/lesson/'+encodeURIComponent(existing.item_id)
    : '/dashboard/lesson/'+encodeURIComponent(entry.item_id)+'?target='+encodeURIComponent(entry.id);
  const savedLabel = existing?.phase === 'ready' ? 'Open saved lesson' : existing?.phase === 'failed' ? 'Resume planning' :
    existing?.phase === 'building' ? 'See preparation progress' : 'Open saved plan';
  const progress = entry.progress === 'secure' || entry.progress === 'demonstrated' ? 'Demonstrated' :
    entry.progress === 'developing' ? 'Developing' : 'Not yet reviewed';
  const familyLink = '/dashboard/explore?'+new URLSearchParams({from_library:'1',topic:entry.title,track:entry.track}).toString();
  return <article className="rounded-xl border border-[#dfd4bd] bg-[#fffdf7] p-4 sm:p-5">
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
      <span className="font-semibold text-[#5e684f]">{entry.grade_label} · {label(entry)}</span>
      {learner&&<span className={entry.progress==='secure'||entry.progress==='demonstrated'?'font-semibold text-[#246342]':'text-[#777063]'}>{progress}</span>}
    </div>
    <h3 className="mt-2 font-serif text-xl leading-snug text-[#183d32]">{entry.title}</h3>
    {entry.description !== entry.title && <p className="mt-2 text-sm leading-6 text-[#37483e]">{entry.description}</p>}
    {learner&&!!entry.missing_foundations&&<p className="mt-2 text-sm text-[#815517]">{entry.missing_foundations} verified prerequisite {entry.missing_foundations===1?'skill needs':'skills need'} review. You can still explore this topic.</p>}
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <Link href={learner?href:familyLink} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#254934] px-4 py-2 text-sm font-semibold text-white">
        <BookOpen aria-hidden="true" size={17}/>{learner?(existing?savedLabel:'Plan a lesson'):'Plan a family unit'}
      </Link>
      {entry.source_title&&<details className="min-w-0 text-xs text-[#5e684f]">
        <summary className="min-h-11 cursor-pointer py-3">Curriculum source</summary>
        <p className="font-medium">{entry.source_title} {entry.source_version}</p>
        {entry.source_url?.startsWith('https://')&&<a className="underline" href={entry.source_url} target="_blank" rel="noopener noreferrer">View source</a>}
        <p className="break-all">{entry.id}</p>
      </details>}
    </div>
  </article>;
}

export function CurriculumLibrary({studentId}:{studentId?:string}) {
  const [filters,setFilters]=useState<LibraryFilters>(initial);
  const [data,setData]=useState<LibraryPage|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  const [retry,setRetry]=useState(0);
  const [expanded,setExpanded]=useState<string[]>([]);
  const [initialized,setInitialized]=useState(false);
  // Bookmark chapter and grade, not free-text search (which could contain personal details).
  useEffect(()=>{
    const query=new URLSearchParams(window.location.search);
    const track=query.get('track')||'';
    const grade=query.get('grade')||'';
    const safeTrack=Object.prototype.hasOwnProperty.call(TRACKS,track)?track:'';
    setFilters(old=>({...old,track:safeTrack,chapter:safeTrack?(query.get('chapter')||'').slice(0,200):'',
      grade:grades.some(option=>option.value===grade)?grade:''}));
    if(safeTrack)setExpanded([safeTrack]);
    setInitialized(true);
  },[]);
  useEffect(()=>{
    if(!initialized)return;
    const query=new URLSearchParams();
    if(filters.track)query.set('track',filters.track);
    if(filters.chapter)query.set('chapter',filters.chapter);
    if(filters.grade!=='')query.set('grade',filters.grade);
    window.history.replaceState(window.history.state,'',window.location.pathname+(query.toString()?'?'+query.toString():''));
  },[initialized,filters.track,filters.chapter,filters.grade]);
  useEffect(()=>{
    if(!initialized)return;
    let active=true;
    setLoading(true);setError('');
    const timer=setTimeout(()=>{
      void browseCurriculumLibrary(filters,studentId)
        .then(result=>{if(active)setData(result);})
        .catch(()=>{if(active){setError('The curriculum library could not load. Please try again.');setData(null);}})
        .finally(()=>{if(active)setLoading(false);});
    },filters.q?250:0);
    return ()=>{active=false;clearTimeout(timer);};
  },[initialized,filters,studentId,retry]);
  function update(patch:Partial<LibraryFilters>) {
    setFilters(old=>({...old,...patch,page:patch.page??1}));
  }
  function choose(track:string,chapter='') {
    setExpanded(old=>old.includes(track)?old:[...old,track]);
    update({track,chapter});
  }
  const hasSelection=!!(filters.track||filters.chapter||filters.q.trim());
  const selected=data?.tracks.find(track=>track.id===filters.track);
  const heading=filters.chapter||selected?.title||(filters.q?'Search results':'Choose a chapter');
  const pageCount=data?Math.max(1,Math.ceil(data.match_count/data.page_size)):1;
  const showResults=hasSelection&&!loading&&!error&&data;
  return <main className="mx-auto max-w-6xl min-w-0 pb-12 text-[#183d32]">
    <header className="rounded-3xl border border-[#b8c9b9] bg-[#183d32] p-5 text-[#fff9ec] sm:p-8">
      <div className="flex flex-wrap items-center gap-3"><BookOpen size={32} aria-hidden="true"/><h1 className="font-serif text-3xl sm:text-4xl">Curriculum Library</h1></div>
      <p className="mt-3 max-w-2xl leading-7">Browse subjects, chapters and learning objectives. Open a saved exploration or plan a new one when you find something you want to learn.</p>
      {data&&<p className="mt-3 text-sm text-[#e9d7a8]">{data.catalog_count.toLocaleString()} available curriculum objectives and concepts</p>}
      <Link href="/dashboard/explore" className="mt-3 inline-block min-h-11 py-2 text-sm font-semibold underline underline-offset-4">My explorations & family units</Link>
      {studentId && <div className="mt-3 flex flex-wrap gap-2" aria-label="Ready-to-open investigations">
        {Object.entries(REFERENCE_LESSONS).filter(([, lesson]) => lesson.library).map(([id, lesson]) =>
          <Link key={id} href={'/dashboard/lesson/' + id} className="inline-flex min-h-11 items-center rounded-lg bg-[#d8b976] px-4 py-2 text-sm font-semibold text-[#183d32]">{lesson.linkLabel}</Link>)}
      </div>}
    </header>
    {!studentId&&<CatalogCoverage/>}
    <section aria-label="Find curriculum" className="mt-5 grid min-w-0 gap-3 rounded-2xl border border-[#dfd4bd] bg-[#fffdf7] p-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
      <label className="grid min-w-0 gap-1 text-sm font-semibold">Search subjects and topics
        <span className="flex min-w-0 items-center gap-2 rounded-lg border border-[#c8c1ad] bg-white px-3"><Search size={18} aria-hidden="true"/>
          <input className="min-h-11 w-full min-w-0 bg-transparent font-normal outline-none focus-visible:ring-2 focus-visible:ring-[#366345]" value={filters.q} maxLength={120}
            onChange={event=>update({q:event.target.value,track:'',chapter:''})} placeholder="Energy, fractions, gardening…" />
        </span>
      </label>
      <label className="grid gap-1 text-sm font-semibold">Learning level
        <select value={filters.grade} onChange={event=>update({grade:event.target.value})} className="min-h-11 rounded-lg border border-[#c8c1ad] bg-white px-3 font-normal">
          {grades.map(grade=><option key={grade.value} value={grade.value}>{grade.label}</option>)}
        </select>
      </label>
      <button type="button" onClick={()=>{setFilters(initial);setExpanded([]);}} className="min-h-11 w-fit text-sm font-semibold underline">Reset filters</button>
    </section>
    {error&&<div role="alert" className="mt-4 rounded-xl border border-[#ab6d49] bg-[#fff5e7] p-4">{error}<button className="ml-3 min-h-11 underline" onClick={()=>setRetry(n=>n+1)}>Try again</button></div>}
    <div className="mt-6 grid min-w-0 gap-5 lg:grid-cols-[minmax(16rem,21rem)_minmax(0,1fr)]">
      <nav aria-label="Curriculum contents" className="min-w-0 rounded-2xl border border-[#dfd4bd] bg-[#fffdf7] p-4">
        <div className="mb-3 flex items-center gap-2"><Compass aria-hidden="true" size={20}/><h2 className="font-serif text-2xl">Table of contents</h2></div>
        {data?.tracks.map(track=>{
          const open=expanded.includes(track.id);
          return <div key={track.id} className="border-t border-[#ebe3d3] py-2">
            <button type="button" aria-expanded={open} className="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg p-2 text-left font-semibold hover:bg-[#f2edde]"
              onClick={()=>setExpanded(old=>old.includes(track.id)?old.filter(id=>id!==track.id):[...old,track.id])}>
              <span>{track.title}<span className="ml-2 text-xs font-normal text-[#6c7260]">{track.count}</span></span>{open?<ChevronDown size={17} aria-hidden="true"/>:<ChevronRight size={17} aria-hidden="true"/>}
            </button>
            {open&&<div className="ml-2 grid gap-1 border-l border-[#cec8b5] pl-2">
              <button type="button" aria-current={filters.track===track.id&&!filters.chapter?'true':undefined} onClick={()=>choose(track.id)}
                className={chapterStyles+' '+(filters.track===track.id&&!filters.chapter?'bg-[#e2ebdc] font-semibold':'hover:bg-[#f2edde]')}>All topics</button>
              {track.chapters.map(chapter=><button key={chapter.title} type="button" aria-current={filters.track===track.id&&filters.chapter===chapter.title?'true':undefined}
                onClick={()=>choose(track.id,chapter.title)} className={chapterStyles+' '+(filters.track===track.id&&filters.chapter===chapter.title?'bg-[#e2ebdc] font-semibold':'hover:bg-[#f2edde]')}>
                {chapter.title} <span className="text-xs text-[#6c7260]">({chapter.count})</span>
              </button>)}
              {!track.chapters.length&&<p className="px-3 py-2 text-sm">No topics match these filters.</p>}
            </div>}
          </div>;
        })}
        {!data&&!error&&<p role="status">Loading contents…</p>}
      </nav>
      <section aria-label="Curriculum topics" aria-busy={loading} className="min-w-0">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-2"><h2 className="font-serif text-2xl sm:text-3xl">{heading}</h2>
          {showResults&&<span className="text-sm text-[#5e684f]">{data.match_count} topics</span>}</div>
        {loading&&<p role="status" className="rounded-xl border border-[#dfd4bd] bg-[#fffdf7] p-5">Finding curriculum topics…</p>}
        {!hasSelection&&!loading&&!error&&<div className="rounded-2xl border border-[#dfd4bd] bg-[#fffdf7] p-6">
          <p className="leading-7">Choose a subject on the table of contents, then open a chapter. You can browse all grades or narrow by level.</p>
          <p className="mt-3 text-sm leading-6">Each entry is an existing curriculum objective or concept, not a promise that a lesson has already been built. New lessons are prepared only when you choose to plan one.</p>
        </div>}
        {showResults&&<div className="grid gap-4">
          {data.items.map(entry=><EntryCard key={entry.id} entry={entry} learner={!!studentId}/>)}
          {!data.items.length&&<p className="rounded-xl border bg-[#fffdf7] p-5">No topics match these filters. Try a different search or learning level.</p>}
          {pageCount>1&&<div className="flex flex-wrap items-center justify-between gap-3">
            <button className="flex min-h-11 items-center gap-2 rounded-lg border bg-[#fffdf7] px-3 disabled:opacity-40" disabled={filters.page===1} onClick={()=>update({page:filters.page-1})}><ChevronLeft size={18} aria-hidden="true"/>Previous</button>
            <span className="text-sm" aria-live="polite">Page {data.page} of {pageCount}</span>
            <button className="flex min-h-11 items-center gap-2 rounded-lg border bg-[#fffdf7] px-3 disabled:opacity-40" disabled={filters.page>=pageCount} onClick={()=>update({page:filters.page+1})}>Next<ChevronRight size={18} aria-hidden="true"/></button>
          </div>}
        </div>}
      </section>
    </div>
  </main>;
}

export default function LibraryPage() {
  const {student,parent,loading}=useStudent();
  if(loading)return <p role="status">Opening the curriculum library…</p>;
  if(!student&&!parent)return <DashboardAccess/>;
  return <CurriculumLibrary key={student?.id||parent?.id} studentId={student?.id}/>;
}
