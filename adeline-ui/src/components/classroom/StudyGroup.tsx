'use client';
import { accountFetch } from '@/lib/account-session';
import Link from 'next/link';
import {useState,useEffect,useCallback} from 'react';
import { scopedBearerToken } from '@/lib/account-auth';

type Group = {id:string;alias:string;child?:string;title:string;item:string;host:boolean;active:boolean;approved:boolean;code?:string;
  posts:{id:string;body:string;alias:string;review:boolean;shared:boolean}[]};
const btn='rounded-xl border border-[#b1c8b5] bg-white px-3 py-2 text-sm font-semibold text-[#183d32] disabled:opacity-50';
const field='min-w-0 w-full rounded-xl border bg-white p-3 text-base text-[#183d32]';
export default function StudyGroup({family=false,item}:{family?:boolean;item?:string}){
  const [data,setData]=useState<{groups:Group[];quick:string[]}>();
  const [code,setCode]=useState('');
  const [draft,setDraft]=useState<Record<string,string>>({});
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const request=useCallback(async(action='',g?:Group,value='')=>{
    if(action)setBusy(true);
    try{
      const headers=new Headers({'Content-Type':'application/json'});
      if(family){
        const token=await scopedBearerToken();
        if(token) headers.set('Authorization','Bearer '+token);
        // Cookie-only parents are verified by the study endpoint itself.
      }
      const response=await accountFetch('/brain/study',{cache:'no-store',headers,method:action?'POST':'GET',
        body:action?JSON.stringify({action,room:g?.id,item,member:g?.alias,value}):undefined});
      const body=await response.json();
      if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Could not update the study group.');
      setData(body);
      if(action){
        setError('');
        if(action==='join')setCode('');
        if(action==='post'&&g&&!body.quick.includes(value))setDraft(old=>({...old,[g.id]:''}));
      }
    }catch(e){setError(e instanceof Error?e.message:'Could not load study groups.');}
    finally{if(action)setBusy(false);}
  },[family,item]);
  useEffect(()=>{
    void request();
    const timer=setInterval(()=>{if(!document.hidden)void request();},15000);
    return ()=>clearInterval(timer);
  },[request]);
  const groups=data?.groups.filter(g=>!item||g.item===item)??[];
  return <section className="my-5 min-w-0 space-y-3 rounded-3xl border border-[#d8ccb8] bg-[#faf6ea] p-5 text-left text-[#183d32] [overflow-wrap:anywhere]">
    <h2 className="font-serif text-2xl">{family?'Class invitations & message review':'Study with friends'}</h2>
    <p className="text-sm">{family?'Review the lesson for personal details before approving. Each invited learner keeps their own lesson copy. Approve typed posts only if appropriate for the group.':'Friends get their own lesson copy. Quick replies appear immediately. Your parent checks typed messages before the group sees them.'}</p>
    {!family&&!item&&<form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();void request('join',undefined,code);}}>
      <input aria-label="Friend invitation code" className={field+' max-w-xs'} value={code} onChange={e=>setCode(e.target.value)} placeholder="Enter a friend's code" maxLength={32}/>
      <button disabled={busy||!code.trim()} className={btn}>Ask to join</button></form>}
    {!family&&item&&data&&!groups.length&&!item.startsWith('group-')&&<button className={btn} disabled={busy} onClick={()=>void request('start')}>Ask my parent to invite friends</button>}
    {error&&<p role="alert">{error}</p>}
    {groups.map(g=><article key={g.id+g.alias} className="space-y-3 rounded-2xl bg-white p-4">
      <strong>{g.child&&g.child+' · '}{g.title}</strong>
      <p className="text-sm">{g.alias} · {g.approved&&g.active?'Group open':'Waiting for parent approval'}</p>
      {family&&(!g.active||!g.approved)&&<button className={btn} disabled={busy} onClick={()=>void request('approve',g)}>{g.host?'Allow invitations':'Approve joining'}</button>}
      {!family&&!item&&g.active&&<Link className="block font-bold underline" href={'/dashboard/lesson/'+encodeURIComponent(g.item)}>Open lesson</Link>}
      {g.host&&g.approved&&<div className="space-y-2">
        <button className={btn} disabled={busy} onClick={()=>void request('invite',g)}>{g.code?'Replace code':'Invite a friend'}</button>
        {g.code&&<><p><code className="select-all text-lg font-bold">{g.code}</code></p>
        <p className="text-sm">Share privately with one friend. They sign in, open Your explorations and enter this code within 24 hours. Replacing it cancels the previous code.</p></>}
      </div>}
      {g.active&&g.approved&&<>
        <div className="max-h-72 space-y-2 overflow-auto" aria-label="Class discussion">
          {g.posts.map(p=><div key={p.id} className="rounded-xl bg-[#eef4ed] p-3">
            <strong>{p.alias}</strong> {p.body}
            {!p.shared&&<p className="text-xs">Private until approved</p>}
            {family&&p.review&&<div className="flex flex-wrap gap-2">
              {!p.shared&&<button className={btn} disabled={busy} onClick={()=>void request('publish',g,p.id)}>Approve message</button>}
              <button className={btn} disabled={busy} onClick={()=>void request('discard',g,p.id)}>Remove message</button>
            </div>}
          </div>)}
        </div>
        {!family&&<><div className="flex flex-wrap gap-2">{data?.quick.map(q=><button key={q} disabled={busy} className={btn} onClick={()=>void request('post',g,q)}>{q}</button>)}</div>
          <textarea className={field} placeholder="Share an idea or question. Leave out personal details." aria-label="Message for class" maxLength={350} value={draft[g.id]||''} onChange={e=>setDraft({...draft,[g.id]:e.target.value})}/>
          <button className={btn} disabled={busy||!draft[g.id]?.trim()} onClick={()=>void request('post',g,draft[g.id])}>Send for parent review</button></>}
      </>}
      <button className="block text-sm underline" disabled={busy} onClick={()=>{if(window.confirm(g.host?'Close this group and remove its discussion for everyone?':'Leave and remove your discussion posts?'))void request('leave',g);}}>{g.host?'Close group':'Leave group'}</button>
    </article>)}
    <button className="text-sm underline" type="button" onClick={()=>void request()}>Refresh discussion</button>
  </section>;
}
