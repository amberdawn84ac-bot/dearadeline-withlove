'use client';
import { guideGradeLabels, sameGradeLanes } from '@/lib/grade-labels';
import { accountFetch, getActiveAccount } from '@/lib/account-session';
import { scopedBearerToken } from '@/lib/account-auth';
import {TRACKS,type ClassroomTrack} from '@/lib/classroom-client';
import Link from 'next/link';
import { initialJourneySelection, journeyBranches, journeySequence, shouldReviewAlignment, targetSelectionPatch } from '@/lib/journey-model';
import JourneyReadiness from './JourneyReadiness';
import { getSavedTodayPlan } from '@/lib/brain-client';
import {useEffect,useState} from 'react';
import {getClassroom,listSavedClassroomWork,type SavedClassroomRecord,prepareClassroom,type ClassroomRequest} from '@/lib/classroom-client';

type CurriculumCandidate={id:string;title:string;track:string;level:string;kind:string};
type Topic={section:string; title:string; question:string; needs:number[]; understanding?:string; independent_evidence?:string; curriculum_candidates?:CurriculumCandidate[]; mapping_status?:'not_checked'|'candidates'|'no_match'|'unavailable'};
type Lane={grade:string;check:string;teach:string;task:string;hint:string;proof:string};
type Guide={opening:string;materials:string[];steps:string[];lanes:Lane[];together:string;reading?:string;teacher_key?:string[];faith_reference?:string;faith_discussion?:string;sources?:{id:string;title:string;url:string;description:string;attribution:string;scope:string;creator_or_issuer?:string;source_date?:string;holding_institution?:string;source_identifier?:string;source_claim_boundary?:string}[]};
type Adaptation={labels:string[];targets:string[];checks:string[];instruction:string;primary_track?:ClassroomTrack|null};
type Part=Topic & {adaptation?:Adaptation|null;target?:string;key:string;selected:boolean;complete:boolean;parent:string;needs_keys:string[];lesson:string;guide?:Guide|null};
export type Unit={journey?:boolean;journey_started?:boolean;weekly?:{week:string;source:string;stamp:string;parent_choice:boolean}|null;parts:Part[];request:ClassroomRequest;revision:number;depth:string;options:string[];foundations:boolean};
const choices=['Hands-on experiments','Primary sources','Living books','Simulations','Deeper Scripture study','Everyday applications','Individual work','Group projects','Careers','Field trips','Entrepreneurship','Credit evidence'];
const btn='min-h-11 rounded-xl border border-[#b8c9b9] bg-white px-3 py-2 font-semibold text-sm text-[#183d32] disabled:opacity-50';
const main='min-h-12 rounded-xl bg-[#183d32] px-4 py-3 font-semibold text-white disabled:opacity-50';
const field='w-full min-w-0 rounded-xl border bg-white p-3 text-base';
const uuid=()=>crypto.randomUUID();
const path=(key:string)=>'/dashboard/lesson/'+encodeURIComponent(key);

export async function unitApi<T>(route:string,body?:unknown,method=body?'POST':'GET',parent=false):Promise<T>{
  const headers=new Headers({'Content-Type':'application/json'});
  if(parent){
    const token=await scopedBearerToken();
    if(token) headers.set('Authorization','Bearer '+token);
    else {
      // The shared HttpOnly cookie can also be the only active parent session.
      const identity=await accountFetch('/brain/auth/dashboard',{cache:'no-store',credentials:'same-origin'});
      if(!identity.ok || (await identity.json()).role!=='PARENT')throw Error('Could not verify the parent account. Please try again.');
    }
  }
  const response=await accountFetch('/brain/unit-maps'+route,{method,cache:'no-store',headers,body:body?JSON.stringify(body):undefined});
  const data=await response.json().catch(()=>null);
  if(!response.ok)throw Error(typeof data?.detail==='string'?data.detail:'Unable to update the unit. Please try again.');
  return data;
}
type Skill={item?:string;submission?:string;id:string;title:string;status:string;attempts:number;due:boolean;track:string};
type Progress={skills:Skill[];next:Skill[];credits:number;courses:{title:string;missing:string[];ready:boolean}[]};
function ProgressPanel({student}:{student:string}){
  const [opening,busy]=useState(false);
  const [warning,warn]=useState('');
  const [data,set]=useState<Progress>();
  const [failed,fail]=useState(false);
  useEffect(()=>{void unitApi<Progress>('/adaptive/progress').then(set).catch(()=>fail(true));},[]);
  if(failed)return <p>Progress unavailable. Reopen this page to retry.</p>;
  if(!data)return null;
  const shown=data.skills.filter(s=>['demonstrated','secure'].includes(s.status)).length;
  return <section className="space-y-3 rounded-2xl border bg-white p-5 [overflow-wrap:anywhere]">
    <h2 className="font-serif text-2xl">What to work on next</h2>
    <p>{shown} of {data.skills.length} tracked skills demonstrated · {data.credits} approved course credits</p>
    {data.next.map(s=><button key={s.id} disabled={opening} className={btn+' block text-left'} onClick={async()=>{
      if(s.item&&s.submission&&student){
        busy(true);warn('');
        try{
          const next=await unitApi<{item:string;request:ClassroomRequest}>('/adaptive/next',{submission:s.submission,item:s.item,skill:s.id});
          if(!await getClassroom(student,next.item))await prepareClassroom(student,next.item,next.request);
          window.location.assign(path(next.item)+'?resume='+encodeURIComponent(s.item));
        }catch{warn('Could not prepare this follow-up. Your saved work is unchanged.');busy(false);}
        return;
      }
      const topic=(s.status==='developing'?'Reteach with a different example and check independently • ':s.due?'Apply in a new situation • ':'Check readiness and teach • ')+s.title;
      window.location.assign(path('new-'+uuid())+'?'+new URLSearchParams({topic:topic.slice(0,500),target:s.id,track:s.track in TRACKS?s.track:'CREATION_SCIENCE'}));
    }}>{s.status==='developing'?'Revisit':s.due?'Review':'Check readiness'} · {s.title}</button>)}
    {opening&&<p role="status">Preparing your follow-up…</p>}
    {warning&&<p role="alert">{warning}</p>}
    {data.courses.map((c,i)=><p key={i}>{c.title} · {c.ready?'Ready for parent review':c.missing.length+' missing skills · pending review'}</p>)}
    <details><summary>All tracked skills</summary>{data.skills.map(s=><p key={s.id}>{s.title} · {s.status} · {s.attempts} evaluations</p>)}</details>
  </section>;
}
export function UnitShelf({student=""}:{student?:string}){
  const [units,set]=useState<{item:string;topic:string;count:number}[]>([]);
  const [error,fail]=useState(false);
  useEffect(()=>{void unitApi<typeof units>('').then(set).catch(()=>fail(true));},[]);
  if(error)return <p>Could not load saved units. Refresh to retry.</p>;
  return <><ProgressPanel student={student}/>{units.length?<section className="space-y-2"><h2 className="font-serif text-3xl">Saved journeys and units</h2>{units.map(u=><Link className="block rounded-xl border bg-white p-4 [overflow-wrap:anywhere]" key={u.item} href={path(u.item)}>{u.topic} · {u.count} investigations →</Link>)}</section>:null}</>;
}
async function outline(request:ClassroomRequest,branch='',parent='',family=false,journey=false){
  const {nodes}=await unitApi<{nodes:Topic[]}>('/outline',{topic:request.topic,branch,track:journey?null:request.track,level:request.level},'POST',family);
  const ids=nodes.map(()=>uuid());
  return nodes.map((node,i):Part=>({...node,key:ids[i],needs_keys:node.needs.map(n=>ids[n-1]),parent,selected:!parent,complete:false,lesson:''}));
}
export async function makeUnit(request:ClassroomRequest,item:string,family=false,journey?:{depth:string;studentId:string}){
  if(journey&&getActiveAccount()?.id!==journey.studentId)throw Error('Your learner session changed.');
  const parts=await outline(request,'','',family,!!journey);
  if(journey&&getActiveAccount()?.id!==journey.studentId)throw Error('Your learner session changed.');
  const unit:Unit={journey:!!journey,journey_started:false,request,parts:journey?initialJourneySelection(parts,journey.depth):parts,depth:journey?.depth||'Comprehensive mastery',revision:0,foundations:true,options:[choices[0],choices[5],choices[6],choices[7]]};
  unit.revision=(await unitApi<{revision:number}>('/'+item,unit,'PUT',family)).revision;
  return unit;
}
function sequence(unit:Unit){return journeySequence(unit.parts,unit.foundations);}

type Child={id:string;name:string;grade:string|null};
function SkillPicker({part,choose,family}:{part:Part;family:boolean;choose:(id:string)=>void}){
  const [q,type]=useState('');
  const [rows,set]=useState<{id:string;title:string}[]>([]);
  const [status,report]=useState('');
  useEffect(()=>{
    set([]);
    if(q.trim().length<2){report('');return;}
    let active=true;
    const timer=setTimeout(()=>{
      report('Searching…');
      unitApi<typeof rows>('/skills/search?q='+encodeURIComponent(q),undefined,'GET',family).then(data=>{
        if(active){set(data);report(data.length?'':'No matches. Try a shorter phrase.');}
      }).catch(()=>{if(active)report('Skill search unavailable.');});
    },350);
    return ()=>{active=false;clearTimeout(timer);};
  },[q,family]);
  return <details><summary className="cursor-pointer font-semibold">Review target · {part.target||'Automatic for individual work'}</summary>
    <p>Individual lessons check the task and evidence against curriculum objectives. Choosing a possible target does not establish alignment or mastery.</p>
    {part.curriculum_candidates?.length ? <div className="space-y-2 py-2">
      <strong>Possible curriculum connections</strong>
      {part.curriculum_candidates.map(c=><button key={c.id} className={btn+' block text-left'} onClick={()=>choose(c.id)}>{c.title} · {TRACKS[c.track as ClassroomTrack]||c.track}{c.level?' · '+c.level:''}</button>)}
    </div> : part.mapping_status==='unavailable' ? <p>Curriculum lookup was unavailable. Search the catalog or retry matching when preparing the investigation.</p> : part.mapping_status==='no_match' ? <p>No catalog suggestion found. This does not prevent exploration.</p> : null}
    <input className={field} maxLength={100} aria-label="Search skills" placeholder="Skill or standard code" value={q} onChange={e=>type(e.target.value)}/>
    <p role="status">{status}</p>
    {part.target&&<button className={btn} onClick={()=>choose('')}>Clear target</button>}
    {rows.map(r=><button key={r.id} className={btn+' block text-left'} onClick={()=>{choose(r.id);type('');}}>{r.id} · {r.title}</button>)}
  </details>;
}

export default function UnitBuilder({initial,item,student,family=false}:{initial:Unit;family?:boolean;item:string;student:string}){
  const [u,set]=useState(initial);
  const [children,roster]=useState<Child[]>([]);
  const [work,records]=useState<SavedClassroomRecord[]>([]);
  const [warning,warn]=useState('');
  const [academic,setAcademic]=useState<{priorityIds:string[];developingIds:string[];gaps:{bucket:string;remaining:number}[]}|null>(null);
  useEffect(()=>{
    if(!initial.journey||family||!student)return;
    let active=true;
    void Promise.allSettled([getSavedTodayPlan(student),unitApi<Progress>('/adaptive/progress')]).then(([plan,progress])=>{
      if(!active)return;
      const saved=plan.status==='fulfilled'?plan.value:null;
      const courses=progress.status==='fulfilled'?progress.value.courses:[];
      const priorityIds=[...(saved?.grade_standards||[]).filter(s=>!s.mastered).map(s=>s.standard_id),...courses.flatMap(course=>course.missing)];
      const developingIds=progress.status==='fulfilled'?progress.value.skills.filter(s=>s.status==='developing').map(s=>s.id):[];
      setAcademic(saved||progress.status==='fulfilled'?{priorityIds,developingIds,gaps:saved?.graduation_progress.is_high_school?saved.credit_gaps.filter(g=>g.remaining>0):[]}:null);
    });
    return ()=>{active=false;};
  },[initial.journey,family,student]);
  useEffect(()=>{
    let active=true;
    if(family)unitApi<Child[]>('/family/children',undefined,'GET',true).then(data=>{if(active)roster(data);}).catch(()=>{if(active)warn('Family list unavailable.');});
    if(!family)listSavedClassroomWork(student).then(data=>{if(active)records(data);}).catch(()=>{if(active)warn('Review history unavailable.');});
    return ()=>{active=false;};
  },[student,family]);
  const [note,msg]=useState('');
  const [busy,lock]=useState(false);
  const [extra,edit]=useState('');
  const [filter,search]=useState('');
  const [show,preview]=useState(!!initial.journey_started);
  const [section,setSection]=useState('');
  const [levels,change]=useState(initial.request.level);
  const grades=guideGradeLabels(levels,u.request.learner_context);
  const order=sequence(u);
  const branches=journeyBranches(u.parts);
  const nextPart=order.find(p=>p.lesson&&(work.find(w=>w.item_id===p.lesson)?.review_status!=='reviewed'||p.adaptation?.targets.some(id=>academic?.developingIds.includes(id))))||order.find(p=>!p.lesson)||order[0];
  const hasPriority=(p:Part)=>!!academic&&!!p.curriculum_candidates?.some(candidate=>academic.priorityIds.includes(candidate.id));
  const selected=u.parts.filter(p=>p.selected);
  const days=({'Quick introduction':1,'Individual investigation':1,'One week':4,'Four weeks':16,'Semester':72} as Record<string,number>)[u.depth]||Number(u.depth)||Math.max(1,order.length);
  const update=(patch:Partial<Unit>)=>{set({...u,...patch});msg('Unsaved changes');};
  const replace=(p:Part,patch:Partial<Part>)=>u.parts.map(x=>x.key===p.key?{...x,...patch}:x);
  async function save(next:Unit){
    if(u.journey&&!family&&getActiveAccount()?.id!==student)throw Error('Your learner session changed.');
    const result=await unitApi<{revision:number}>('/'+item,next,'PUT',family);
    const saved={...next,revision:result.revision};
    set(saved);msg('Unit saved');return saved;
  }
  async function run(fn:()=>Promise<unknown>){
    lock(true);msg('Working…');
    try{await fn();}catch(e){msg(e instanceof Error?e.message:'Please retry.');}finally{lock(false);}
  }
  async function start(p:Part,guideOnly=false){
    const request={...u.request,level:levels};
    const savedGuide=p.guide;
    const guide=(savedGuide&&(p.lesson||sameGradeLanes(savedGuide.lanes,grades)))?savedGuide:
      await unitApi<Guide>('/guide',{subject:request,focus:p,grades,depth:u.depth,options:u.options,teacher_mode:family},'POST',family);
    if(guideOnly){await save({...u,request,parts:replace(p,{guide,adaptation:null})});return;}
    let adaptation=savedGuide===guide?p.adaptation:null;
    if(!adaptation&&!p.lesson&&guide.lanes.length===1){
      msg('Checking curriculum targets and earlier work…');
      try{
        adaptation=await unitApi<Adaptation>('/adaptive/plan',{lane:guide.lanes[0],title:p.title,question:p.question,target:p.target||''});
      }catch(e){
        await save({...u,parts:replace(p,{guide,adaptation:null})});
        throw Error('Guide saved. Curriculum matching failed. Retry or select a review target manually.');
      }
    }
    // Review both matched and unmatched plans before lesson generation.
    if(shouldReviewAlignment(u.journey,p.lesson,adaptation,p.adaptation,savedGuide===guide)){
      await save({...u,request,parts:replace(p,{guide,adaptation})});
      msg(adaptation?.targets.length?'Your route is personalized. Check the foundations below or begin the investigation.':'No confident curriculum match. Review the target or choose to explore without automatic credit.');
      return;
    }
    const lesson=p.lesson||'new-'+uuid();
    await save({...u,request,parts:replace(p,{guide,lesson,adaptation})});
    msg('Teaching guide saved. Planning your interactive lesson…');
    await prepareClassroom(student,lesson,{...request,materials:guide.materials.join(', ').slice(0,2000),track:adaptation?.primary_track||request.track,targets:adaptation?.targets??(guide.lanes.length===1?(p.target?[p.target]:request.targets):[]),topic:(request.topic+' — '+p.title).slice(0,500),action:'plan',
      learning_need:[p.question,...guide.lanes.map(l=>l.grade+' — '+l.teach+' Task: '+l.task+' Evidence: '+l.proof),...(adaptation?[adaptation.instruction]:[]),p.understanding||'',p.independent_evidence||'',u.depth,u.options.join(', '),guide.lanes.length===1?'Teach only grade '+guide.lanes[0].grade:'Teach each grade separately after a common hook.',guide.opening,guide.reading||''].join('\n').slice(0,2000)});
    msg('Your guide and interactive lesson are ready to open.');
  }
  const move=(i:number,step:number)=>{const parts=[...u.parts];parts.splice(i+step,0,...parts.splice(i,1));update({parts});};
  return <section className="mx-auto min-w-0 max-w-4xl space-y-5 [overflow-wrap:anywhere]">
    {!family&&<Link className="underline" href={u.journey?'/dashboard/journeys':'/dashboard/spaces'}>{u.journey?'← My journeys':'All explorations'}</Link>}
    <h1 className="font-serif text-4xl">{u.request.topic}</h1>
    <p>{u.weekly&&family?'This is an editable four-day teaching pack. Change the route as your family learns; assigned learner work is preserved.':u.journey?'Choose where you want to go. Explore the entire topic or follow the questions that interest you. Adeline will check your foundations before each investigation.':'Choose the whole unit or just the questions you want to investigate. Expand a topic to add smaller investigations.'}</p>
    <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 rounded-2xl border bg-[#fff9ec] p-3">
      <strong>{selected.length} selected · {order.length} to study</strong>
      <button className={btn} disabled={busy} onClick={()=>void run(()=>save(u))}>Save</button>
      <button className={main} disabled={busy||(!show&&!order.length)} onClick={()=>void run(async()=>{await save({...u,journey_started:u.journey?!show:u.journey_started});preview(!show);window.scrollTo(0,0);})}>{show?'Edit map':u.journey?'Build my journey':'Build my unit'}</button>
      <p role="status" className="w-full text-sm">{note}</p>
    </div>
    {warning&&<p role="alert">{warning}</p>}
    {family&&show&&<section className="space-y-2 rounded-2xl border border-[#b8c9b9] bg-[#fffdf7] p-4">
      <h2 className="font-serif text-xl">Share the selected journey</h2>
      <p className="text-sm">Each learner receives a separate copy at their working grade, with their own readiness checks, lessons and independent evidence. Existing copies are never overwritten.</p>
      {children.map(child=><button type="button" key={child.id} className={btn+' mr-2'} disabled={busy||!child.grade||!selected.length} onClick={()=>void run(async()=>{
        const saved=await save(u);
        const result=await unitApi<{created:boolean}>('/'+item+'/assign-journey',{child:child.id,grade:child.grade,revision:saved.revision},'POST',true);
        msg(result.created?'Journey assigned to '+child.name+'.':'A journey already exists for '+child.name+'. Existing work preserved.');
      })}>Assign to {child.name} · {child.grade||'set grade first'}</button>)}
    </section>}
    <fieldset disabled={busy} className="min-w-0 space-y-4">
    {!show?<>
      <label className="block">{family?'Grades together · separate with commas':'Working level'}<input className={field} value={levels} maxLength={100} placeholder="1, 6, 11" onChange={e=>{change(e.target.value);update({request:{...u.request,level:e.target.value,learner_context:null}});}}/></label>
      <label className="block">Study length<select className={field} value={/^\d+$/.test(u.depth)?'Custom':u.depth} onChange={e=>update({depth:e.target.value==='Custom'?'8':e.target.value})}>
        {['Quick introduction','Individual investigation','One week','Four weeks','Semester','Comprehensive mastery','Custom'].map(x=><option key={x}>{x}</option>)}</select></label>
      {/^\d+$/.test(u.depth)&&<label>Study days<input className={field} type="number" min={1} max={365} value={u.depth} onChange={e=>update({depth:String(Math.max(1,Math.min(365,Number(e.target.value))))})}/></label>}
      <details><summary className="cursor-pointer font-bold">Include in lessons · {u.options.length}</summary>
      <div className="grid gap-2 py-3 sm:grid-cols-2">{choices.map(x=><label key={x}><input type="checkbox" checked={u.options.includes(x)} onChange={e=>update({options:e.target.checked?[...u.options,x]:u.options.filter(v=>v!==x)})}/> {x}</label>)}</div></details>
      <label className="block"><input type="checkbox" checked={u.foundations} onChange={e=>update({foundations:e.target.checked})}/> Include suggested foundations before selected topics</label>
      <div className="flex flex-wrap gap-2">{['Select all','Clear all','Recommend'].map((x,k)=><button key={x} className={btn} onClick={()=>update({parts:u.parts.map((p,i)=>({...p,selected:k===0||(k===2&&!p.complete&&(i===0||i===u.parts.length-1||!u.parts.slice(0,i).some(t=>t.section===p.section)||(!!u.journey&&hasPriority(p))))}))})}>{x}</button>)}</div>
      {u.journey&&<section aria-label="Explore topic branches" className="space-y-3">
        <h2 className="font-serif text-2xl">Explore the branches</h2>
        {academic?.gaps.length ? <details className="rounded-xl bg-[#fffdf7] p-3"><summary>Academic priorities from your saved plan</summary>{academic.gaps.map(g=><p key={g.bucket}>{g.bucket}: {g.remaining} credits remaining</p>)}<p className="text-sm">Connections are suggestions only; validated independent evidence and course review determine credit.</p></details>:null}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {branches.map(b=><article key={b.title} className={'rounded-2xl border p-4 '+(section===b.title?'border-[#183d32] bg-[#e2eddd]':'bg-[#fffdf7]')}>
            <button type="button" className="block min-h-11 w-full text-left font-serif text-xl" aria-pressed={section===b.title} onClick={()=>setSection(section===b.title?'':b.title)}>{b.title}</button>
            <p className="text-sm">{b.selected} of {b.items.length} selected</p>
            <button type="button" className="mt-2 min-h-11 text-sm font-semibold underline" onClick={()=>update({parts:u.parts.map(p=>p.section===b.title?{...p,selected:b.selected!==b.items.length}:p)})}>{b.selected===b.items.length?'Remove branch':'Choose branch'}</button>
          </article>)}
        </div>
        {section&&<button type="button" className={btn} onClick={()=>setSection('')}>Show every investigation</button>}
      </section>}
      <input className={field} placeholder="Find a question or topic" aria-label="Filter map" value={filter} onChange={e=>search(e.target.value)}/>
      {u.parts.map((p,i)=>(section&&section!==p.section)||!([p.title,p.section,p.question].join(' ').toLowerCase().includes(filter.toLowerCase()))?null:<article className="rounded-2xl border bg-white p-4" key={p.key}>
        <small>{p.parent?u.parts.find(t=>t.key===p.parent)?.title+' → ':''}{p.section}</small>
        <label className="block py-2 text-lg font-semibold"><input type="checkbox" checked={p.selected} onChange={e=>update({parts:replace(p,{selected:e.target.checked})})}/> {p.title}</label>
        <p>{p.question}</p>
        {u.journey&&hasPriority(p)&&<p className="mt-2 text-sm font-semibold text-[#315d46]">Possible connection to a current academic priority (alignment still needs checking)</p>}
        {!!p.needs_keys.length&&<p className="my-2 text-sm">Suggested teaching order: builds on {p.needs_keys.map(k=>u.parts.find(t=>t.key===k)?.title).join(', ')}</p>}
        {p.lesson&&work.filter(w=>w.item_id===p.lesson).slice(0,1).map(w=><p key={w.id}>Latest saved work · {w.review_status||'Awaiting review'} {w.next_steps.join(' ')}</p>)}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {!u.parts.some(t=>t.parent===p.key)&&<button className={btn} onClick={()=>void run(async()=>{const more=await outline({...u.request,level:levels},p.title,p.key,family,!!u.journey);const parts=[...u.parts];parts.splice(i+1,0,...more);search('');await save({...u,parts});})}>Expand</button>}
          <button className={btn} disabled={!i} aria-label={'Move up '+p.title} onClick={()=>move(i,-1)}>↑</button>
          <button className={btn} disabled={i===u.parts.length-1} aria-label={'Move down '+p.title} onClick={()=>move(i,1)}>↓</button>
          <label><input type="checkbox" checked={p.complete} onChange={e=>update({parts:replace(p,{complete:e.target.checked})})}/> {u.journey?'Set aside (not mastery)':'Already covered'}</label>
          {p.lesson&&<Link className="underline" href={path(p.lesson)+'?unit='+encodeURIComponent(item)}>Revisit</Link>}
        </div>
      </article>)}
      <input className={field} value={extra} maxLength={150} placeholder="Add your own investigation" aria-label="New investigation" onChange={e=>edit(e.target.value)}/>
      <button className={btn} disabled={extra.trim().length<2} onClick={()=>{update({parts:[...u.parts,{key:uuid(),title:extra.trim(),section:'Our questions',question:'What can we discover about '+extra.trim()+'?',needs:[],needs_keys:[],complete:false,selected:true,parent:'',lesson:''}]});edit('');}}>Add investigation</button>
    </>:<>
      <p>{levels} · {days} planned study days. Lessons are prepared as you open each investigation. Previously prepared lessons keep their original settings.</p>
      {u.journey&&<nav aria-label="Your learning route" className="space-y-3 rounded-2xl border border-[#b8c9b9] bg-[#fffdf7] p-4">
        <h2 className="font-serif text-2xl">Your learning route</h2>
        <p className="text-sm">{order.length} investigations. The route follows suggested topic order; actual readiness is checked before teaching.</p>
        {nextPart&&<a href={'#journey-'+nextPart.key} className={main+' inline-flex items-center'}>Next discovery: {nextPart.title} ↓</a>}
        <ol className="grid gap-2 sm:grid-cols-2">{order.map((part,index)=><li key={part.key}>
          <a href={'#journey-'+part.key} className={'flex min-h-11 items-center gap-2 rounded-xl border px-3 py-2 text-sm '+(part.key===nextPart?.key?'border-[#183d32] bg-[#e2eddd]':'bg-white')}>
            <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#183d32] text-white">{index+1}</span>
            <span className="min-w-0 flex-1">{part.title}<small className="block">{part.lesson?'Lesson saved':!part.selected?'Suggested foundation':part.section}</small></span>
            <span aria-hidden="true">→</span>
          </a>
        </li>)}</ol>
      </nav>}
      {order.map((p,i)=>{
        const first=1+Math.floor(i*days/order.length),last=Math.max(first,Math.floor((i+1)*days/order.length));
        return <article id={u.journey?'journey-'+p.key:undefined} className="scroll-mt-32 space-y-3 rounded-2xl border bg-white p-5" key={p.key}>
          <small>Day {first}{last>first?'–'+last:''} · {p.selected?p.section:'Prerequisite'}</small>
          <h2 className="font-serif text-2xl">{p.title}</h2><p>{p.question}</p>
          {p.understanding&&<p><b>Understand:</b> {p.understanding}</p>}
          {p.independent_evidence&&<p><b>Show independently:</b> {p.independent_evidence}</p>}
          {p.adaptation&&<div className="rounded-xl bg-[#f5f7ec] p-3">
            <strong>{p.adaptation.targets.length?'Planned skills':'No confident match · work will be saved without automatic credit'}</strong>
            {p.adaptation.labels.map(x=><p key={x}>{x}</p>)}
            {p.adaptation.checks.map(x=><p key={x}>{x}</p>)}
          </div>}
          {u.journey&&p.adaptation?.targets.length? <JourneyReadiness key={p.key+':'+u.revision} item={item} part={p.key} grade={levels} studentId={student} />:null}
          {u.journey&&p.lesson&&work.filter(w=>w.item_id===p.lesson).slice(0,1).map(w=><div key={w.id} className="rounded-xl bg-[#faf6ea] p-3"><strong>Saved work</strong><p>{w.review_status==='reviewed'?'Reviewed evidence — inspect your feedback':w.review_status==='needs_review'?'Another look is needed':'Work saved; no mastery claim'}</p>{w.next_steps.map((s,j)=><p key={j}>{s}</p>)}</div>)}
          {!p.lesson&&<SkillPicker family={family} part={p} choose={target=>update({parts:replace(p,targetSelectionPatch(target,p.target))})}/>}
          {family&&(!p.guide||(!p.lesson&&!sameGradeLanes(p.guide.lanes,grades)))&&<button className={btn} onClick={()=>void run(()=>start(p,true))}>{p.guide?'Update family guide for changed grades':'Prepare family guide for assignment'}</button>}
          {family&&p.guide&&!p.lesson&&!sameGradeLanes(p.guide.lanes,grades)&&<p role="status">The saved guide uses the previous grade levels. Updating it will not change any child's existing assigned work.</p>}
          {p.guide&&<>{p.guide.faith_reference&&<div className="rounded-xl bg-[#f5f7ec] p-3"><strong>Daily Bread · {p.guide.faith_reference}</strong><p>{p.guide.faith_discussion}</p></div>}<strong>Try this together</strong><p>{p.guide.opening}</p>{p.guide.reading&&<div className="rounded-xl bg-[#fff9ec] p-4"><h3 className="font-semibold">Read together</h3><p className="whitespace-pre-wrap leading-7">{p.guide.reading}</p></div>}
            {p.guide.sources?.length?<div className="space-y-2 rounded-xl border border-[#d9cfbc] p-3"><h3 className="font-semibold">Source materials</h3>{p.guide.sources.map(source=><div key={source.id}><a className="font-semibold underline" href={source.url.startsWith('https://')?source.url:undefined} target="_blank" rel="noopener noreferrer">{source.title}</a><p className="text-sm">{source.description}</p><p className="text-xs">{[source.creator_or_issuer,source.source_date,source.holding_institution,source.source_identifier].filter(Boolean).join(" · ")}</p><p className="text-xs">{source.attribution} · {source.scope}</p>{source.source_claim_boundary && <p className="text-sm"><strong>Evidence limits:</strong> {source.source_claim_boundary}</p>}</div>)}</div>:null}<p>Gather {p.guide.materials.join(', ')||'no special materials'}</p>
            <ol className="list-decimal pl-5">{p.guide.steps.map((step,j)=><li key={j}>{step}</li>)}</ol>
            {p.guide.lanes.map(l=><details key={l.grade} className="space-y-2 rounded-xl bg-[#faf6ea] p-3">
              <summary className="cursor-pointer font-bold">Grade {l.grade}</summary>
              {children.map(c=><button className={btn} key={c.id} onClick={()=>void run(async()=>{
                const saved=await save(u);
                const result=await unitApi<{created:boolean}>('/'+item+'/assign/'+p.key,{child:c.id,grade:l.grade,revision:saved.revision},'POST',true);
                msg(result.created?'Assigned to '+c.name+' in My units.':'Already assigned. Existing work preserved.');
              })}>Assign grade {l.grade} to {c.name} (grade {c.grade||'unknown'})</button>)}
              <p>{l.check}</p><p>{l.teach}</p><p><b>Your turn</b> · {l.task}</p><details><summary>Need a hint?</summary>{l.hint}</details><p><b>Show what you learned</b> · {l.proof}</p>
            </details>)}<p>{p.guide.together}</p>{family&&!!p.guide.teacher_key?.length&&<details className="rounded-xl border border-[#d9cfbc] bg-[#fffdf7] p-4"><summary className="cursor-pointer font-semibold">Parent answer key and assessment guidance</summary><ul className="list-disc space-y-2 pl-5 pt-2">{p.guide.teacher_key.map((answer,j)=><li key={j}>{answer}</li>)}</ul><p className="mt-2 text-sm">Use these exemplars to guide feedback. Academic credit requires independently evaluated evidence.</p></details>}</>}
          <div className="flex flex-wrap gap-2">
            {p.lesson&&<Link className={main} href={path(p.lesson)+'?unit='+encodeURIComponent(item)}>Open interactive lesson</Link>}
            {!family&&<button className={btn} onClick={()=>void run(()=>start(p))}>{p.lesson?'Retry lesson planning':u.journey?(p.adaptation?(p.adaptation.targets.length?'Begin investigation':'Explore without automatic credit'):'Personalize this investigation'):'Prepare this investigation'}</button>}
            <button className={btn} onClick={()=>void run(()=>save({...u,parts:replace(p,{complete:true})}))}>{u.journey?'Set aside (no credit)':'Mark covered (no credit)'}</button>
          </div>
        </article>;
      })}
      {!order.length&&<p>All selected investigations are covered. Edit the map to revisit a topic.</p>}
    </>}
    </fieldset>
  </section>;
}


export function ParentUnits({expanded=false}:{expanded?:boolean}={}){
  const [active,open]=useState<{unit:Unit;item:string}>();
  const [maps,list]=useState<{topic:string;item:string}[]>([]);
  const [topic,edit]=useState('');
  const [level,grades]=useState('');
  const [track,pick]=useState<ClassroomTrack>('CREATION_SCIENCE');
  const [busy,lock]=useState(false);
  const [error,fail]=useState('');
  const [reload,refresh]=useState(expanded?1:0);
  const [shelfError,setShelfError]=useState('');
  const [loadingShelf,setLoadingShelf]=useState(expanded);
  useEffect(()=>{
    if(!expanded)return;
    const query=new URLSearchParams(window.location.search);
    if(query.get('from_library')!=='1')return;
    const title=query.get('topic');
    const selected=query.get('track');
    if(title)edit(previous=>previous || title.slice(0,500));
    if(selected&&selected in TRACKS)pick(selected as ClassroomTrack);
  },[expanded]);
  useEffect(()=>{
    if(!reload)return;
    let current=true;
    setLoadingShelf(true);
    setShelfError('');
    void Promise.all([
      unitApi<typeof maps>('',undefined,'GET',true),
      unitApi<Child[]>('/family/children',undefined,'GET',true),
    ]).then(([saved,kids])=>{
      if(!current)return;
      list(saved);
      grades(previous=>previous || Array.from(new Set(kids.map(k=>k.grade).filter(Boolean))).join(', '));
    }).catch(e=>{
      if(current)setShelfError(e instanceof Error?e.message:'Unable to load family units.');
    }).finally(()=>{if(current)setLoadingShelf(false);});
    return ()=>{current=false;};
  },[reload]);

  async function load(item:string){
    lock(true);fail('');
    try{
      const unit=item==='create'?undefined:await unitApi<Unit>('/'+item,undefined,'GET',true);
      if(item==='create'){
        const id='new-'+uuid();
        open({item:id,unit:await makeUnit({topic:topic.trim(),track,level,targets:[],materials:'',action:'plan'},id,true)});
      }else if(unit)open({item,unit});
      else fail('Unit unavailable.');
    }catch(e){fail(e instanceof Error?e.message:'Unable to load units.');}finally{lock(false);}
  }
  const content=<>
    {loadingShelf&&<p role="status" className="mt-3">Opening family units…</p>}
    {shelfError&&<div role="alert"><p>{shelfError}</p><button type="button" className={btn} onClick={()=>refresh(n=>n+1)}>Try loading units again</button></div>}
    {error&&<p role="alert">{error}</p>}
    {active?<><button className={btn} onClick={()=>{open(undefined);refresh(n=>n+1);}}>Back to saved units</button>
      <UnitBuilder family initial={active.unit} student="" item={active.item}/></>:<fieldset disabled={busy||loadingShelf||!!shelfError} className="mt-4 min-w-0 space-y-3">
      <p>Choose investigations, build the unit and prepare a family guide. Open a grade to assign it to a child. Each child can find their copy under My units.</p>
      <label className="block">Topic<input className={field} maxLength={500} value={topic} onChange={e=>edit(e.target.value)}/></label>
      <label className="block">Grades<input className={field} maxLength={100} placeholder="1, 6, 11" value={level} onChange={e=>grades(e.target.value)}/></label>
      <select aria-label="Track" className={field} value={track} onChange={e=>pick(e.target.value as ClassroomTrack)}>{Object.entries(TRACKS).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
      <button className={main} disabled={topic.trim().length<3||!level.trim()} onClick={()=>void load('create')}>{busy?'Loading…':'Map the full unit'}</button>
      {maps.length>0&&<h3 className="pt-3 text-lg font-bold">Saved family units</h3>}
      {maps.map(m=><button className={btn+' block'} key={m.item} onClick={()=>void load(m.item)}>{m.topic}</button>)}
    </fieldset>}
  </>;
  const panel='min-w-0 rounded-2xl border border-[#d9cfbc] bg-[#fffdf7] p-5 text-[#183d32] sm:p-7';
  if(expanded)return <section className={panel}><h2 className="text-2xl font-bold">Family units and assignments</h2>{content}</section>;
  return <details className={panel} onToggle={e=>{if(e.target===e.currentTarget&&e.currentTarget.open&&!active)refresh(n=>n+1);}}>
    <summary className="cursor-pointer text-xl font-bold">Family units and assignments</summary>
    {content}
  </details>;
}
