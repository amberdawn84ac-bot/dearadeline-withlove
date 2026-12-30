'use client';
import { useEffect, useState } from 'react';
import { accountFetch, getActiveAccount } from '@/lib/account-session';
import { TRACKS, type ClassroomTrack } from '@/lib/classroom-client';
type Skill={id:string;title:string;status:'unknown'|'developing'|'demonstrated'|'secure';action:string;track?:string|null};
type Readiness={targets:Skill[];foundations:Skill[];graph_incomplete:boolean;additional_foundations:number;unresolved_targets:string[]};
const label=(s:Skill)=>s.status==='secure'||s.status==='demonstrated'?'Demonstrated in prior work':s.status==='developing'?'Needs another example':'Not yet checked';
export default function JourneyReadiness({item,part,grade,studentId}:{item:string;part:string;grade:string;studentId:string}) {
  const [data,setData]=useState<Readiness|null>(null);
  const [error,setError]=useState('');
  const [refresh,setRefresh]=useState(0);
  const [opening,setOpening]=useState(false);
  useEffect(()=>{
    let active=true;setData(null);setError('');
    void accountFetch('/brain/unit-maps/'+encodeURIComponent(item)+'/readiness/'+encodeURIComponent(part),{cache:'no-store'})
      .then(async response=>{if(!response.ok)throw Error('Readiness could not be checked.');return await response.json() as Readiness;})
      .then(packet=>{if(active)setData(packet);}).catch(()=>{if(active)setError('Readiness is temporarily unavailable. Adeline checks it again when planning the lesson.');});
    return ()=>{active=false;};
  },[item,part,refresh]);
  async function detour(s:Skill){
    if(opening||!s.track||!(s.track in TRACKS))return;
    if(getActiveAccount()?.id!==studentId){setError('Your learner session changed.');return;}
    setOpening(true);
    try {
      const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([item,part,s.id,grade])));
      const key=Array.from(new Uint8Array(hash)).slice(0,16).map(n=>n.toString(16).padStart(2,'0')).join('');
      const topic=(s.status==='developing'?'Revisit and explain independently: ':'Check readiness and learn: ')+s.title;
      const params=new URLSearchParams({topic:topic.slice(0,500),target:s.id,track:s.track as ClassroomTrack,level:grade.slice(0,100),journeyReturn:item});
      if(getActiveAccount()?.id!==studentId) throw Error('Session changed');
      window.location.assign('/dashboard/lesson/new-foundation-'+key+'?'+params.toString());
    } catch {setError('Could not open the foundation. Your journey is saved.');setOpening(false);}
  }
  return <section className="space-y-3 rounded-xl border border-[#b8c9b9] bg-[#f5f7ec] p-4" aria-label="Personal readiness">
    <div className="flex items-center justify-between gap-2"><h3 className="font-semibold">Your foundations</h3><button type="button" className="min-h-11 text-sm underline" onClick={()=>setRefresh(n=>n+1)}>Refresh</button></div>
    {error&&<p role="alert">{error}</p>}
    {!data&&!error&&<p role="status">Checking your earlier evidence…</p>}
    {data&&<>
      {data.targets.length>0&&<div><p className="font-semibold">What this investigation aims to teach</p>{data.targets.map(s=><p key={s.id} className="text-sm">{s.title} · {label(s)}</p>)}</div>}
      {data.foundations.map(s=><div key={s.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-[#b8c9b9] pt-2">
        <div className="min-w-0 flex-1"><p className="text-sm font-semibold">{s.title}</p><p className="text-xs">{label(s)}</p></div>
        {s.status!=='demonstrated'&&s.status!=='secure'&&s.track&&s.track in TRACKS&&<button type="button" className="min-h-11 rounded-xl border border-[#b8c9b9] bg-white px-3 text-sm font-semibold" disabled={opening} onClick={()=>void detour(s)}>{s.status==='developing'?'Revisit':'Check or learn'}</button>}
      </div>)}
      {!data.foundations.length&&<p className="text-sm">No verified prerequisite found in the current graph. This does not establish readiness.</p>}
      {(data.graph_incomplete||data.additional_foundations>0||data.unresolved_targets.length>0)&&<p className="text-sm">The curriculum graph is incomplete or the prerequisite list was limited. Adeline will check understanding during the lesson.</p>}
      <p className="text-xs">This reflects evaluated work, not attendance or a grade-level assumption. You can also diagnose and learn foundations inside your investigation.</p>
    </>}
  </section>;
}
