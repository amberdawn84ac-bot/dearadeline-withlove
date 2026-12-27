'use client';

import { accountFetch } from '@/lib/account-session';
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { scopedBearerToken } from '@/lib/account-auth';
import { importLegacyOpportunities, type ImportIssue } from '@/lib/opportunity-import';



type Scope = 'LOCAL' | 'STATE' | 'NATIONAL';
type Opportunity = {
  id: string; title: string; url: string; source: string; scope: Scope;
  category: string; location: string; grades: string; description: string;
  deadline?: string | null; verification_status: 'LIVE_SOURCE' | 'DIRECTORY';
  parent_review_required: boolean; checked?: string;
};


const stages = ['Saved', 'Preparing', 'Parent review', 'Applied', 'Awarded', 'Completed'];
type Plan = {
  owner: string; item: Opportunity; revision: number; stage: string;
  due?: string | null; age?: number | null; min_age?: number | null;
  min_grade?: number | null; max_grade?: number | null;
  rules?: string; decision?: string; reviewed?: string; venue?: string;
  requirements?: string[]; done?: string[]; project?: boolean; evidence?: string;
  assessment?: {sealed:boolean; evidence_saved?:boolean; suggested_standard_codes?:string[]; credit_hours:number; course_title:string; standards_mastered:string[]; adeline_note:string; mastery_question?:string};
  pending?: number; started?: string; removedOnServer?: boolean;
};
type DraftFields = {
  stage:string; due:string|null; age:number|null; min_age:number|null; min_grade:number|null; max_grade:number|null;
  rules:string; decision:string; venue:string; skills:string; done:string[]; project:boolean; evidence:string;
};
type DraftRecord = {link:string; revision:number; base_revision:number; fields:DraftFields|null; item:Opportunity|null};
type DraftWrite = {owner:string; link:string; revision:number; base_revision:number; fields:DraftFields|null};
type Profile = {owner:string; name:string; grade:number; managed:boolean; leads:Opportunity[]; plans:Plan[]; drafts?:DraftRecord[]};
type ChangeResult = {plan?:Plan; draft?:DraftRecord|null; removed?:boolean};
type Change = (plan:Plan & {draft_revision?:number}, action?:string) => Promise<ChangeResult | undefined>;
type SyncDraft = (body:DraftWrite) => Promise<DraftRecord>;
function draftFields(p:Plan, skills:string, managed:boolean):DraftFields {
  const requirements=Array.from(new Set(skills.split('\n').map(s=>s.trim()).filter(Boolean)));
  return {
    stage:p.stage, due:p.due||null, age:p.age??null, min_age:p.min_age??null, min_grade:p.min_grade??null, max_grade:p.max_grade??null,
    rules:p.rules||'', decision:managed?(p.decision||'Unchecked'):'Unchecked', venue:p.venue||'', skills,
    done:requirements.filter(r=>p.done?.includes(r)), project:!!p.project,
    evidence:managed||p.assessment?.sealed?'':p.evidence||'',
  };
}
function signature(fields:DraftFields|null) {
  return fields===null?'':JSON.stringify(Object.keys(fields).sort().map(k=>[k,fields[k as keyof DraftFields]]));
}
function draftKey(fields:DraftFields|null, base:number) {return fields===null?'':base+':'+signature(fields);}
function restore(initial:Plan, record:DraftRecord|null|undefined, managed:boolean) {
  const fields=record?.fields;
  if(!fields)return {p:initial,skills:(initial.requirements||[]).join('\n')};
  const {skills, ...editable}=fields;
  const p:Plan={...initial,...editable,revision:record!.base_revision};
  if(managed||initial.assessment?.sealed)p.evidence=initial.evidence;
  if(!managed)p.decision=initial.decision;
  return {p,skills};
}
function updateDraft(person:Profile, draft:DraftRecord) {
  const old=person.drafts?.find(d=>d.link===draft.link);
  if(old&&old.revision>draft.revision)return person;
  return {...person,drafts:[...(person.drafts||[]).filter(d=>d.link!==draft.link),draft]};
}
function visiblePlans(person:Profile):Plan[] {
  return [...person.plans,...(person.drafts||[]).flatMap(d=>
    d.fields&&d.item&&!person.plans.some(p=>p.item.url===d.link)?
      [{owner:person.owner,item:d.item,revision:d.base_revision,stage:'Saved',removedOnServer:true}]:[])];
}
const api = '/brain/api/opportunities';
const button = 'rounded-xl border border-[#aabdaa] bg-white px-3 py-2 text-sm font-bold text-[#294c35] disabled:opacity-50';
const input = 'mt-1 block w-full rounded-lg border border-[#bfcbbe] bg-white px-3 py-2 text-sm font-normal';
const primary = 'rounded-xl bg-[#294c35] px-4 py-2 text-sm font-bold text-white disabled:opacity-50';
const today = () => new Date().toLocaleDateString('sv-SE');
const days = (due:string) => Math.round((Date.parse(due) - Date.parse(today())) / 86400000);
function countdown(plan:Plan) {
  if (!plan.due) return 'Confirm deadline';
  const n = days(plan.due);
  return plan.due + ' · ' + (n < 0 ? 'Past deadline' : n === 0 ? 'Due today' : n === 1 ? 'Due tomorrow' : n + ' days left');
}

async function request(family:boolean, accountId:string, body?:object, endpoint='/board') {
  const headers = new Headers({'Content-Type':'application/json'});
  if (family) {
    const token = await scopedBearerToken();
    if (token) headers.set('Authorization', 'Bearer ' + token);
  }
  const res = await accountFetch(api + endpoint + '?expected_account=' + encodeURIComponent(accountId), {headers, method:body ? 'POST' : 'GET', cache:'no-store', keepalive:endpoint==='/board/draft', body:body ? JSON.stringify(body) : undefined});
  if (!res.ok) {
    const info = await res.json().catch(() => ({}));
    throw Error(typeof info.detail === 'string' ? info.detail : 'Could not sync. Check your entries, then refresh.');
  }
  return res.json();
}

function calendar(p:Plan) {
  if (!p.due) return;
  const stamp = new Date().toISOString().replace(/[-:]/g,'').split('.')[0] + 'Z';
  const title = p.item.title.replace(/[\\,;\r\n]/g,' ').slice(0,100);
  const lines = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Dear Adeline//Scout//EN','BEGIN:VEVENT',
    'UID:'+encodeURIComponent(p.item.id+'-'+p.owner)+'@dearadeline.co','DTSTAMP:'+stamp,
    'DTSTART;VALUE=DATE:'+p.due.replace(/-/g,''),'SUMMARY:Deadline - '+title,
    ...[7,1].flatMap(n=>['BEGIN:VALARM','TRIGGER:-P'+n+'D','ACTION:DISPLAY','DESCRIPTION:Opportunity deadline','END:VALARM']),
    'END:VEVENT','END:VCALENDAR',''];
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/calendar'}));
  link.download = 'opportunity.ics';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

export default function OpportunityBoard(props: {
  accountId:string; family?:boolean; storageKey?:string; children?:(save:(item:Opportunity)=>ReactNode)=>ReactNode;
}) {
  return <AccountBoard key={props.accountId + ':' + !!props.family} {...props} />;
}

function AccountBoard({ accountId, family=false, storageKey='', children }: Parameters<typeof OpportunityBoard>[0]) {
  const latest = useRef(0);
  const [profiles,setProfiles] = useState<Profile[]>([]);
  const [message,setMessage] = useState('');
  const [issues,setIssues] = useState<ImportIssue[]>([]);
  const [syncing,setSyncing] = useState(true);
  const [loaded,setLoaded] = useState(false);
  const [loadError,setLoadError] = useState(false);
  const alive = useRef(false);
  const [busy,setBusy] = useState(false);
  const [tab,setTab] = useState(family ? 'Applications' : 'Discover');
  const lock = useRef(false);
  const refresh = useCallback(async (allowImport=true) => {
    const version = ++latest.current;
    const active = () => alive.current && version === latest.current;
    let data:Profile[] = await request(family,accountId);
    if (!active()) return;
    if (allowImport && !family && storageKey === 'scout:v1:' + accountId
        && data.length === 1 && data[0].owner === accountId && !data[0].managed) {
      let storage: Storage | undefined;
      try { storage = window.localStorage; } catch { /* Browser may disable local storage. */ }
      const problems = storage ? await importLegacyOpportunities(storage,storageKey,accountId,
        body => request(false,accountId,body),active) : [];
      if (!active()) return;
      setIssues(problems);
      data = await request(false,accountId);
    }
    if (active()) {
      setProfiles(previous=>data.map(person=>{
        const missing=previous.find(old=>old.owner===person.owner)?.plans.filter(
          plan=>!person.plans.some(saved=>saved.item.url===plan.item.url))||[];
        // Preserve an open editor when a second device removes its card.
        // Only retain drafts for learners still authorized in this response.
        const previousDrafts=previous.find(old=>old.owner===person.owner)?.drafts||[];
        // A list request may have started before a draft write finished.
        // Acknowledged revisions (including tombstones) must never move backward.
        let next={...person,plans:[...person.plans,...missing.map(plan=>({...plan,removedOnServer:true}))]};
        for(const draft of previousDrafts)next=updateDraft(next,draft);
        return next;
      }));
      setLoaded(true);
      setLoadError(false);
    }
  },[family,storageKey,accountId]);
  const reload = useCallback(async () => {
    if (lock.current || !alive.current) return;
    lock.current=true;
    setSyncing(true);
    try { await refresh(); }
    catch (e) { if (alive.current) { setLoadError(true); setMessage(e instanceof Error ? e.message : 'Could not load your saved applications.'); } }
    finally { lock.current=false; if (alive.current) setSyncing(false); }
  },[refresh]);
  useEffect(()=>{
    alive.current=true;
    void reload();
    const run=()=>void reload();
    window.addEventListener('focus',run);
    return ()=>{ alive.current=false; ++latest.current; lock.current=false; window.removeEventListener('focus',run); };
  },[reload]);
  const change:Change = async (p,action='save') => {
    if (lock.current || !alive.current) return;
    if(action==='dismiss'){
      setProfiles(current=>current.map(person=>person.owner!==p.owner?person:{
        ...person,plans:person.plans.filter(old=>old.item.url!==p.item.url)
      }));
      return;
    }
    lock.current=true;
    setBusy(true);
    setMessage('');
    try {
      const result = await request(family,accountId,{...p, action});
      if (!alive.current) return;
      const saved:Plan|undefined = result.plan;
      // A committed save remains confirmed even if the next list fetch fails.
      setProfiles(current=>current.map(person=>person.owner!==p.owner ? person : {
        ...person, plans: [...person.plans.filter(old=>old.item.url!==p.item.url), ...(saved?[saved]:[])]
      }));
      if(result.draft)setProfiles(current=>current.map(person=>person.owner===p.owner?updateDraft(person,result.draft):person));
      setMessage(action==='remove' ? 'Removed from applications.' : 'Saved to your account.');
      return result as ChangeResult;
    } catch (err) {
      if (alive.current) {
        setMessage(err instanceof Error ? err.message : 'Refresh to check the latest changes.');
        // Reveal the latest server revision without replacing unsaved editor notes.
        try { await refresh(false); } catch { /* Keep local form and original error. */ }
      }
      return undefined;
    } finally { lock.current=false; if (alive.current) setBusy(false); }
  };
  const syncDraft:SyncDraft = useCallback(async body=>{
    try {
      const result:DraftRecord=await request(family,accountId,body,'/board/draft');
      if(alive.current)setProfiles(current=>current.map(person=>person.owner===body.owner?updateDraft(person,result):person));
      return result;
    } catch(err) {
      // Reload the remote revision, but keep the editor's local notes.
      if(alive.current)void reload();
      throw err;
    }
  },[family,accountId,reload]);
  const entries = profiles.flatMap(person=>visiblePlans(person).map(p=>({person,p})))
    .sort((a,b)=>(a.p.due||'9999').localeCompare(b.p.due||'9999'));
  const soon = entries.filter(({p})=>!p.removedOnServer&&p.due && days(p.due)<=14 && days(p.due)>=0 && stages.indexOf(p.stage)<3);
  function save(item:Opportunity,person=profiles[0]) {
    if (!person) return null;
    const saved = person.plans.find(p=>p.item.url===item.url&&!p.removedOnServer);
    return <button type="button" disabled={busy||syncing||!loaded} className={button+' my-2 block'} onClick={()=>saved ? setTab('Applications') :
      void change({owner:person.owner,item,revision:0,stage:'Saved'})}>{saved ? saved.stage+' · View applications' : 'Save for '+person.name}</button>;
  }
  return <>
    <section className="my-5 rounded-3xl border border-[#d8ccb8] bg-[#f6f5ea] p-4 text-[#294c35] sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-serif text-2xl">{family?'Family opportunities':'Opportunity Scout'}</h2>
        <button className={button} type="button" disabled={busy||syncing} onClick={()=>{setMessage('');void reload();}}>Refresh</button>
      </div>
      {!!soon.length && <div className="my-3 rounded-xl bg-[#fff0cf] p-3">
        <strong>Due in the next two weeks</strong>
        {soon.map(({p,person})=><p key={p.owner+p.item.url}>{person.name} · {p.item.title} · {countdown(p)}</p>)}
      </div>}
      <div className="my-3 flex flex-wrap gap-2">{(family?['Applications','Daily picks']:['Discover','Daily picks','Applications']).map(t=>
        <button type="button" key={t} className={tab===t?primary:button} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}{t==='Applications'?' ('+entries.length+')':''}</button>)}</div>
      <p role="status" className="sticky top-2 z-10 rounded-lg bg-[#fff4df] text-sm">{busy?'Saving…':syncing?'Opening saved applications…':message}</p>
      {loadError && <p role="alert">The account could not be synchronized. Use Refresh to retry.</p>}
      {issues.length>0 && <details className="my-3 rounded-xl border bg-white p-3">
        <summary className="cursor-pointer font-semibold">{issues.length} old browser save(s) still on this device</summary>
        <p className="my-2 text-sm">No newer account plan was overwritten. Compare the saved versions before changing them.</p>
        <ul className="list-disc pl-5">{issues.map((issue,i)=><li key={i}>{issue.title}{issue.stage?' · '+issue.stage:''} — {issue.reason}</li>)}</ul>
      </details>}
      <div hidden={tab!=='Applications'}>
        {loaded&&!entries.length && <p>Save a listing to plan deadlines, prerequisites and coursework.</p>}
        {entries.map(({person,p})=><Editor key={p.owner+'\n'+p.item.url} initial={p} person={person}
          remote={person.drafts?.find(d=>d.link===p.item.url)} busy={busy||syncing} change={change} syncDraft={syncDraft}/>)}
      </div>
      {tab==='Daily picks' && <>
        <p className="text-sm">Daily searches use state, grade and topics drawn from interests. Check rules and dates at the source.</p>
        {profiles.map(person=><div key={person.owner}>
          <h3 className="mt-4 font-bold">{person.name} · Grade {person.grade}</h3>
          {!person.leads.length && <p>No recent leads. The scout checks at 5:30 a.m. Central.</p>}
          <div className="grid gap-3 lg:grid-cols-2">{person.leads.map(item=><article key={item.url} className="rounded-xl bg-white p-4">
            <p className="text-xs uppercase">{item.category.replace(/_/g,' ')} · Found {item.checked?.slice(0,10)}</p>
            <a className="font-bold underline" href={item.url} target="_blank" rel="noreferrer">{item.title} ↗</a>
            <p className="text-sm">{item.description}</p>{save(item,person)}
          </article>)}</div>
        </div>)}
      </>}
    </section>
    {tab==='Discover' && children?.(item=>save(item))}
  </>;
}

function Travel({venue}:{venue:string}) {
  const [start,setStart]=useState('');
  const [end,setEnd]=useState('');
  const [result,setResult]=useState('');
  async function route(){
    setResult('Checking route…');
    try {
      const res=await accountFetch(api+'/route?origin='+start+'&destination='+end,{cache:'no-store'});
      const data=await res.json();
      setResult(res.ok ? data.miles+' driving miles · about '+data.minutes+' minutes one way' : 'Check ZIPs or use directions.');
    } catch {setResult('Unable to calculate. Use directions instead.');}
  }
  return <details className="my-3"><summary className="cursor-pointer font-bold">Estimate travel</summary>
    <p>ZIP centers only. Calculating sends ZIPs to Zippopotam.us and coordinates to OSRM. Route data © OpenStreetMap contributors.</p>
    <div className="my-2 flex flex-wrap items-end gap-2">
      <label>Starting ZIP<input className={input} inputMode="numeric" value={start} onChange={e=>{setResult('');setStart(e.target.value.replace(/\D/g,'').slice(0,5));}}/></label>
      <label>Venue ZIP<input className={input} inputMode="numeric" value={end} onChange={e=>{setResult('');setEnd(e.target.value.replace(/\D/g,'').slice(0,5));}}/></label>
      <button type="button" className={button} disabled={start.length!==5||end.length!==5} onClick={()=>void route()}>Calculate</button>
    </div>
    <p role="status">{result}</p>
    {(venue||end) && <a target="_blank" rel="noreferrer" className="underline" href={'https://www.google.com/maps/dir/?api=1&travelmode=driving&destination='+encodeURIComponent(venue||end)}>Open driving directions in Google Maps ↗</a>}
  </details>;
}
const work:Record<string,string>={
  AGRICULTURE:'Build an animal or crop care plan. Compare two supply budgets and justify your choice.',
  GRANTS:'Draft a proposal with an itemized budget and measurable outcomes.',
  BUSINESS:'Calculate break-even sales, then pitch a product to a potential customer.',
  LEADERSHIP:'Interview a stakeholder and defend a policy proposal using two sources.',
  SCIENCE_MATH:'Test a prediction. Graph the results and explain one limitation.',
  ART_DESIGN:'Create two drafts, gather critique and document your revisions.',
  PERFORMANCE:'Record a rehearsal, evaluate it against the judging criteria and revise.',
  WRITING_POETRY:'Write a submission, annotate revisions and explain your intended effect.',
  SCHOLARSHIP:'Draft a personal statement and compare the costs covered by two awards.',
  INTERNSHIP:'Research the role, prepare a work sample and reflect on mentor feedback.',
  SERVICE:'Measure a community need, carry out a service project and evaluate its impact.',
  TRAINING:'Demonstrate a new skill and write a troubleshooting guide for a beginner.',
  CLUBS:'Design and lead a club activity. Collect feedback and revise the lesson.',
  PAID_WORK:'Prepare a sample estimate showing time, material costs and net earnings.',
};
function Editor({initial,person,busy,change,syncDraft,remote}:{initial:Plan;person:Profile;busy:boolean;change:Change;syncDraft:SyncDraft;remote?:DraftRecord}){
  const [p,set]=useState(()=>restore(initial,remote,person.managed).p);
  const [skills,setSkills]=useState(()=>restore(initial,remote,person.managed).skills);
  const [known,setKnown]=useState<DraftRecord|null>(remote||null);
  const [incoming,setIncoming]=useState<DraftRecord|null>(null);
  const [saving,setSaving]=useState(false);
  const [resolving,setResolving]=useState(false);
  const [failure,setFailure]=useState<{key:string;message:string}|null>(null);
  const baseline=useRef(initial);
  const alive=useRef(false);
  const writing=useRef(false);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  const requirements=Array.from(new Set(skills.split('\n').map(s=>s.trim()).filter(Boolean)));
  const done=requirements.filter(r=>p.done?.includes(r));
  const gaps=requirements.filter(r=>!done.includes(r));
  const wait=Math.max(0,(p.min_grade??0)-person.grade,p.age==null?0:(p.min_age??0)-p.age);
  const past=p.max_grade!=null && person.grade>p.max_grade;
  const future=p.max_grade!=null && person.grade+wait>p.max_grade;
  const fields=draftFields({...p,assessment:initial.assessment||p.assessment},skills,person.managed);
  const dirty=signature(fields)!==signature(draftFields(baseline.current,(baseline.current.requirements||[]).join('\n'),person.managed));
  const conflict = p.revision !== initial.revision || !!initial.removedOnServer;
  const desired=dirty||(conflict&&!!known?.fields)?fields:null;
  const key=draftKey(desired,p.revision);
  const acknowledged=draftKey(known?.fields||null,known?.base_revision||0);
  const pending=key!==acknowledged;
  const reset=(plan:Plan,record?:DraftRecord|null)=>{
    baseline.current=plan;
    const value=restore(plan,record,person.managed);
    set(value.p);setSkills(value.skills);
  };
  useEffect(()=>{
    if(!remote||remote.revision<=(known?.revision||0)||writing.current)return;
    if(draftKey(remote.fields,remote.base_revision)===key){
      setKnown(remote);setIncoming(null);setFailure(null);return;
    }
    if(pending){setIncoming(remote);return;}
    setKnown(remote);reset(initial,remote);setIncoming(null);setFailure(null);
  // Compare only the version/keys, not the stable object identities from a board refresh.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  },[remote,known?.revision,key,pending,saving]);
  useEffect(()=>{
    if(conflict&&!dirty&&!known?.fields&&!incoming&&!initial.removedOnServer&&!saving)reset(initial);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  },[conflict,initial,dirty,known,incoming,saving]);
  const write=async(nextFields:DraftFields|null,base:number,revision:number)=>{
    if(writing.current)return undefined;
    writing.current=true;setSaving(true);setFailure(null);
    try {
      const result=await syncDraft({owner:p.owner,link:p.item.url,revision,base_revision:base,fields:nextFields});
      if(!alive.current)return undefined;
      setKnown(result);
      return result;
    } catch(err) {
      if(alive.current)setFailure({key:draftKey(nextFields,base),message:err instanceof Error?err.message:'Draft could not be saved.'});
      return undefined;
    } finally {
      writing.current=false;if(alive.current)setSaving(false);
    }
  };
  useEffect(()=>{
    if(!pending||busy||saving||incoming||failure?.key===key)return;
    const timer=window.setTimeout(()=>{void write(desired,p.revision,known?.revision||0);},600);
    return ()=>window.clearTimeout(timer);
  // The serialized key includes every editable field and the base revision.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  },[key,acknowledged,pending,busy,saving,incoming,failure?.key,known?.revision]);
  useEffect(()=>{
    if(!pending&&!saving&&!incoming)return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue='';};
    const navigate=(event:MouseEvent)=>{
      if(event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      const anchor=event.target instanceof Element?event.target.closest('a[href]'):null;
      if(!(anchor instanceof HTMLAnchorElement)||anchor.target==='_blank'||anchor.hasAttribute('download'))return;
      const destination=new URL(anchor.href,window.location.href);
      if(destination.origin===window.location.origin&&destination.pathname!==window.location.pathname
          &&!window.confirm('Your draft has not been confirmed. Leave this page anyway?')){
        event.preventDefault();event.stopPropagation();
      }
    };
    window.addEventListener('beforeunload',warn);
    document.addEventListener('click',navigate,true);
    return ()=>{window.removeEventListener('beforeunload',warn);document.removeEventListener('click',navigate,true);};
  },[pending,saving,incoming]);
  const useOther=()=>{
    if(!incoming)return;
    setKnown(incoming);reset(initial,incoming);setIncoming(null);setFailure(null);
  };
  const keepMine=async()=>{
    if(!incoming)return;
    if(!window.confirm('Replace the other device’s private draft with these notes? The official application will not change.'))return;
    setResolving(true);
    try {
      const result=await write(fields,p.revision,incoming.revision);
      if(result)setIncoming(null);
    } finally {if(alive.current)setResolving(false);}
  };
  const discard=async()=>{
    if(!window.confirm('Discard your private draft and load the official application?'))return;
    setResolving(true);
    try {
      const result=await write(null,known?.base_revision||p.revision,known?.revision||0);
      if(result){reset(initial);setIncoming(null);if(initial.removedOnServer)void change(initial,'dismiss');}
    } finally {if(alive.current)setResolving(false);}
  };
  const rebase=async()=>{
    if(!window.confirm('Keep your draft instead of the latest saved field values? Review all fields before officially saving.'))return;
    setResolving(true);
    try {
      const result=await write(fields,initial.revision,known?.revision||0);
      if(result){reset(initial,result);}
    } finally {if(alive.current)setResolving(false);}
  };
  const save=async(action='save',recreate=false)=>{
    if(pending||saving||incoming||writing.current)return;
    const result=await change({...p,revision:recreate?0:p.revision,requirements,done,draft_revision:known?.revision||0},action);
    if(result?.plan) {
      setKnown(result.draft||null);
      reset(result.plan);
      setFailure(null);setIncoming(null);
    }
  };
  const assessment=p.assessment;
  const cutoff=p.due?days(p.due):null;
  return <details className="my-3 min-w-0 [overflow-wrap:anywhere] rounded-2xl border border-[#e2dccb] bg-white p-4 text-sm">
    <summary className="cursor-pointer"><strong>{person.name} · {initial.item.title}</strong>
      <span className="mt-1 block">{initial.stage} · {countdown(initial)} · {initial.decision==='Unchecked'?'Needs review':'Parent review · '+initial.decision+' '+initial.reviewed}</span>
    </summary>
    <fieldset disabled={busy||resolving} className="mt-3 min-w-0 space-y-3">
      <p role="status">{saving?'Saving private draft…':incoming?'Two devices have different draft changes.':
        pending?'Draft not yet confirmed. Keep this page open.':known?.fields?'Private draft saved to your account. Not submitted.':'No unsaved changes.'}</p>
      {failure&&<p role="alert">{failure.message} {pending&&!incoming&&<button className={button} type="button" disabled={saving} onClick={()=>setFailure(null)}>Retry draft save</button>}</p>}
      {pending&&!incoming&&!saving&&<button type="button" className={button} onClick={()=>void write(desired,p.revision,known?.revision||0)}>Save private draft now</button>}
      {incoming&&<div role="alert" className="rounded-xl border border-[#c9af79] bg-[#fff4df] p-3">
        Another device changed your private draft. Your notes are still here.
        <details className="my-2"><summary>View other device’s draft</summary>
          <pre className="whitespace-pre-wrap break-words">{incoming.fields?JSON.stringify(incoming.fields,null,2):'Draft was discarded.'}</pre>
        </details>
        <div className="flex flex-wrap gap-2"><button type="button" className={button} disabled={saving} onClick={useOther}>Use other device’s draft</button>
          <button type="button" className={button} disabled={saving} onClick={()=>void keepMine()}>Keep my notes instead</button></div>
      </div>}
      {initial.removedOnServer ? <div role="alert">This application was removed on another device. Your own saved draft remains available.
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" className={button} disabled={pending||saving||!!incoming} onClick={()=>void save('save',true)}>Save as a new application</button>
          <button type="button" className={button} disabled={saving||!!incoming} onClick={()=>void discard()}>Discard draft and dismiss</button>
        </div>
      </div> : conflict && <div role="alert">The official application changed while you were editing. Your draft has not overwritten it.
        <details className="my-2"><summary>View latest saved fields</summary>
          <pre className="whitespace-pre-wrap break-words">{JSON.stringify(draftFields(initial,(initial.requirements||[]).join('\n'),person.managed),null,2)}</pre>
        </details>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={button} disabled={saving||!!incoming} onClick={()=>void discard()}>Discard draft and load saved version</button>
          <button type="button" className={button} disabled={saving||!!incoming} onClick={()=>void rebase()}>Keep draft and review against latest</button>
        </div>
      </div>}
      {!conflict&&(dirty||known?.fields)&&!incoming&&<button type="button" className={button} disabled={saving} onClick={()=>void discard()}>Discard private draft</button>}
      <a className="font-bold underline" href={initial.item.url} target="_blank" rel="noreferrer">Check organizer rules at {new URL(initial.item.url).hostname} ↗</a>
      <p>Confirm homeschool eligibility, dates, fees, residency and age cutoffs. {p.item.deadline && 'Search snippet suggests '+p.item.deadline+'.'}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <label>Application stage<select className={input} value={p.stage} onChange={e=>set({...p,stage:e.target.value})}>{stages.map(s=><option key={s}>{s}</option>)}</select></label>
        <label>Deadline<input type="date" className={input} value={p.due||''} onChange={e=>set({...p,due:e.target.value||null})}/></label>
      </div>
      {p.due && <button type="button" className={button} onClick={()=>calendar(p)}>Download calendar reminders · 7 days and 1 day before</button>}
      <label className="block">Venue or public address<input className={input} maxLength={200} value={p.venue||''} onChange={e=>set({...p,venue:e.target.value})}/></label>
      <Travel venue={p.venue||''}/>
      <label className="block">Rules and source notes<textarea className={input} maxLength={800} value={p.rules||''} onChange={e=>set({...p,rules:e.target.value})}/></label>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {(['age','min_age','min_grade','max_grade'] as const).map((key,i)=><label key={key}>{['Age at cutoff','Minimum age','First grade allowed','Last grade allowed'][i]}
          <input className={input} type="number" min={0} max={i<2?100:16} value={p[key]??''} onChange={e=>set({...p,[key]:e.target.value===''?null:Number(e.target.value)})}/></label>)}
      </div>
      <p className="rounded-xl bg-[#f4f5ec] p-3">{past?'Above the listed grade range.':future?'The age and grade windows may not overlap.':wait?'Estimated wait of '+wait+' school year(s), assuming annual advancement. Recheck the next cycle.':p.min_age!=null && p.age==null?'Enter age at cutoff to compare.':'No conflict in entered minimums. Verify all remaining rules.'} {cutoff!==null && cutoff<0 && 'This deadline has passed.'}</p>
      {person.managed ? <label className="block">Parent decision after checking rules<select className={input} value={p.decision} onChange={e=>set({...p,decision:e.target.value})}>
        <option>Unchecked</option><option>Eligible</option><option>Ineligible</option>
      </select></label> : <p>Changes to the rules, deadline or prerequisites require a new parent review.</p>}
      <label className="block font-bold">Prerequisites · one per line<textarea className={input} value={skills} maxLength={6000} placeholder={'Build a portfolio\nLearn Python\nAsk for a reference'} onChange={e=>setSkills(e.target.value)}/></label>
      {requirements.map(r=><label key={r} className="block"><input type="checkbox" checked={done.includes(r)} onChange={e=>set({...p,done:e.target.checked?[...done,r]:done.filter(d=>d!==r)})}/> {r}</label>)}
      {!!gaps.length && <ol className="list-decimal pl-5">{gaps.map(r=>{
        const target=new Date((p.started||today())+'T12:00:00');
        const span=p.due?Math.round((Date.parse(p.due)-Date.parse(p.started||today()))/86400000):0;
        target.setDate(target.getDate()+(span>0&&!wait?Math.floor(span*(requirements.indexOf(r)+1)/(requirements.length+1)):7*(requirements.indexOf(r)+1)));
        return <li key={r}>By {target.toLocaleDateString()} · Practice or complete “{r}” and collect proof.</li>;
      })}</ol>}
      <label className="block font-bold"><input type="checkbox" checked={!!p.project} onChange={e=>set({...p,project:e.target.checked})}/> Turn into coursework</label>
      {p.project && <div className="space-y-3 rounded-xl bg-[#f4f5ec] p-4">
        <h4 className="font-bold">Project · {p.item.title}</h4>
        <ol className="list-decimal space-y-1 pl-5"><li>Summarize the organizer’s requirements and choose a deliverable.</li>
          <li>{work[p.item.category]||'Prepare a practice entry and score it against the official criteria.'}</li>
          <li>Explain your decisions, include evidence and describe how you improved the result.</li></ol>
        <label className="block">Student work and reflection<textarea className={input} rows={5} readOnly={person.managed||assessment?.sealed} value={p.evidence||''} maxLength={1700} onChange={e=>set({...p,evidence:e.target.value})}/></label>
        {assessment && <div><strong>{assessment.course_title} · {assessment.sealed?assessment.credit_hours+' credits recorded':assessment.evidence_saved?'Evidence saved for parent review':'Credit not recorded'}</strong>
          <p>{(assessment.suggested_standard_codes ?? assessment.standards_mastered).join(', ')}</p><p>{assessment.adeline_note}</p><p>{assessment.mastery_question}</p></div>}
        {!person.managed && !assessment?.sealed && <button type="button" className={button} disabled={busy||conflict||pending||saving||!!incoming||(p.evidence||'').trim().length<40} onClick={()=>save('assess')}>Submit work for parent review</button>}
        <p>Only demonstrated learning can earn credit. Submission can update the transcript.</p>
      </div>}
      <div className="flex flex-wrap gap-3"><button type="button" className={primary} disabled={busy||conflict||pending||saving||!!incoming} onClick={()=>void save()}>Save changes</button>
        <button type="button" className={button} disabled={busy||conflict||pending||saving||!!incoming} onClick={()=>{if(window.confirm('Remove this plan and notes? Existing transcript records are unchanged.')) save('remove');}}>Remove</button></div>
    </fieldset>
  </details>;
}
