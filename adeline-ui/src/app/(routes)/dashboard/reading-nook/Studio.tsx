'use client'
import {useRef,useState} from 'react'

type Part={start:number,heading:string,outline:string,scene:string,text?:string,image?:string}
export type Plan={title:string,guide:string,blurb:string,parts:Part[],cover?:string}
const defaults={age:'Ages 6–9',mode:'Modernize vocabulary and syntax',count:10,style:'Soft watercolor and pencil on cream paper',art:'Cover and every section',notes:'Preserve the author’s voice and historical setting.',credit:'Dear Adeline Classics',trim:'6in 9in'}
export type Brief=typeof defaults
export type Book={title:string,id:string,author:string,sourceUrl:string}

export function edition(book:Book,b:typeof defaults,p:Plan){
  const escape=(s:string)=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
  const image=(src?:string)=>src?.startsWith('data:image/jpeg;base64,')?'<img alt="" src="'+src.replace(/[^a-z0-9:/+,;=]/gi,'')+'">':''
  return '<!doctype html><html lang="en"><meta charset="utf-8"><title>'+escape(p.title)+'</title><style>@page{size:'+b.trim+';margin:.7in}body{margin:auto;max-width:38em;font:13pt/1.48 Georgia,serif;color:#213f33}section{break-before:page}header,h2{text-align:center}img{display:block;width:100%;max-width:4.5in;margin:1em auto;break-inside:avoid}h2{break-after:avoid}p{white-space:pre-line;orphans:3;widows:3}@media screen{body{padding:5%}section{margin-top:5em}}</style><header><h1>'+escape(p.title)+'</h1>'+image(p.cover)+escape(book.author)+'<p>'+escape(b.credit)+'</p></header><section><h2>About this edition</h2><p>'+escape(p.blurb)+'</p><p>Based on '+escape(book.title)+' by '+escape(book.author)+'\n'+escape(book.sourceUrl)+'\n'+escape(b.mode)+' · '+escape(b.credit)+'</p></section>'+
    p.parts.map(a=>'<section><h2>'+escape(a.heading)+'</h2>'+image(a.image)+'<p>'+escape(a.text||'')+'</p></section>').join('')+'</html>'
}

export default function Studio({book}:{book:Book}){
  const [stock,setStock]=useState(.002252)
  async function publish(format:string){
    if(!plan)return
    warn('');status('Preparing files…')
    try{
      const {epub,printFiles}=await import('./publish')
      const file=format==='epub'?await epub(book,brief,plan):await printFiles(book,brief,plan,stock)
      const link=document.createElement('a')
      link.href=URL.createObjectURL(file);link.download=book.id+'.'+format;link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),60000)
    }catch(e){warn(e instanceof Error?e.message:'Export failed')}finally{status('')}
  }
  const dialog=useRef<HTMLDialogElement>(null)
  const [brief,setBrief]=useState<Brief>(()=>book.id.startsWith('little-just-so-')?{
    ...defaults,age:'Ages 1–3',mode:'Short picture book retelling',count:12,trim:'8in 8in',
    credit:'Little Just So Stories · Dear Adeline Classics',
    style:'Hand-painted watercolor on warm white paper, soft washes and generous white space.'+
      (book.id==='little-just-so-4'?' Round lavender-gray baby elephant, oversized peach-pink ears, gentle expression. Clearly visible rounded stubby nose until it stretches into a trunk.':''),
    notes:'Aim for 260 words across 12 two-page spreads. Gentle humor, repetition, sound play and a satisfying ending. Keep peril gentle. No hitting or racial stereotypes.'
  }:defaults)
  const [plan,setPlan]=useState<Plan>()
  const [password,setPassword]=useState('')
  const [busy,status]=useState('')
  const [error,warn]=useState('')
  const path='/classics-draft/'+encodeURIComponent(book.id)
  async function open(){
    dialog.current?.showModal()
    try{
      const saved=await (await caches.open('classics-v1')).match(path)
      if(saved){const data=await saved.json();setBrief(data.brief);setPlan(data.plan)}
    }catch{warn('Browser storage unavailable. Enable site storage to save drafts.')}
  }
  async function run(action:string){
    warn('');status('Saving…')
    let draft=plan && structuredClone(plan)
    async function save(){
      setPlan(draft && structuredClone(draft))
      await (await caches.open('classics-v1')).put(path,Response.json({brief,plan:draft}))
    }
    async function ask(step:string,label:string,index=-1){
      status(label)
      const response=await fetch('/api/classics',{method:'POST',headers:{Authorization:'Bearer '+password,'Content-Type':'application/json'},
        body:JSON.stringify({id:book.id,brief,step,index,previous:draft?.parts[index-1]?.text?.slice(-2000),
          plan:draft && {...draft,cover:undefined,parts:draft.parts.map(({start,heading,outline,scene})=>({start,heading,outline,scene}))}})})
      if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Server unavailable. Retry to resume.')
      const data=await response.json()
      if(!response.ok)throw Error(data.error)
      return data.value
    }
    try{
      if(action==='reset')draft=undefined
      if(action==='plan')draft=await ask('plan','Reading the original and planning…')
      await save()
      if(action!=='build'||!draft)return
      if(brief.art!=='None'&&!draft.cover){draft.cover=await ask('art','Painting the cover…');await save()}
      for(const [i,a] of draft.parts.entries()){
        const label=(i+1)+' of '+draft.parts.length
        if(!a.text?.trim()){a.text=await ask('text','Writing '+label,i);await save()}
        if(brief.art==='Cover and every section'&&!a.image){a.image=await ask('art','Illustrating '+label,i);await save()}
      }
    }catch(e){warn(e instanceof Error?e.message:'Save failed.')}finally{status('')}
  }
  const complete=plan&&(brief.art==='None'||plan.cover)&&plan.parts.every(a=>a.text?.trim()&&(brief.art!=='Cover and every section'||a.image))
  const button='rounded-lg bg-[#2F4731] text-white px-4 py-2 font-bold disabled:opacity-50'
  const field='block w-full border rounded-lg p-2 bg-white font-normal mb-3'
  return <>
    <button className="mt-3 text-sm font-bold text-[#915509]" onClick={open}>Create edition →</button>
    <dialog onClose={()=>setPassword("")} ref={dialog} onCancel={e=>{if(busy)e.preventDefault()}} className="m-auto rounded-3xl w-[94vw] max-w-2xl bg-[#FFFAEF] p-6 text-[#2F4731] backdrop:bg-black/50">
      <fieldset disabled={!!busy} className="min-w-0 space-y-3">
        <button className="float-right" onClick={()=>dialog.current?.close()}>Close ×</button>
        <small>DEAR ADELINE · CLASSICS STUDIO</small>
        <h2 className="text-2xl font-serif">{book.title}</h2>
        <p className="text-xs">One draft per book in this browser. Save edits before closing. Generation uses paid credits. Keep this window open during production.</p>
        <label>OpenAI API key or configured studio password<input autoComplete="off" type="password" className={field} value={password} onChange={e=>setPassword(e.target.value)}/></label><p className="text-xs">Your key passes through Dear Adeline to OpenAI for paid requests. It is cleared when you close this dialog. Drafts and illustrations remain on this device.</p>
        {!plan ? <>
          {Object.entries({age:'Who will read it?',mode:'How much should change?',count:'How many sections or story spreads?',art:'Which illustrations?',style:'Art direction and character details',notes:'What should we preserve, change or add?',credit:'Edition credit',trim:'Print size'}).map(([k,label])=>{
            const key=k as keyof typeof defaults
            const options=({mode:[defaults.mode,'Original wording','Short picture book retelling','Annotated family read-aloud with discussion questions'],art:[defaults.art,'Cover only','None'],trim:['6in 9in','8in 8in','8.5in 11in']} as Record<string,string[]>)[key]
            const props={className:field,value:brief[key],onChange:(e:React.ChangeEvent<HTMLInputElement|HTMLSelectElement>)=>setBrief({...brief,[key]:key==='count'?Number(e.target.value):e.target.value})}
            return <label key={k}>{label}{options?<select {...props}>{options.map(o=><option key={o}>{o}</option>)}</select>:<input {...props} type={key==='count'?'number':'text'} min={2} max={40}/>}</label>
          })}
          <button className={button} disabled={!password} onClick={()=>run('plan')}>Create editorial plan</button>
        </> : <>
          {(['title','guide','blurb'] as const).map(k=><label key={k}>{k==='guide'?'Illustration continuity guide':k}<textarea className={field} value={plan[k]} onChange={e=>setPlan({...plan,[k]:e.target.value})}/></label>)}
          {plan.cover&&<img className="w-64 mx-auto" src={plan.cover} alt="Front cover"/>}
          {plan.parts.map((a,i)=><details key={i} className="border-t pt-2">
            <summary className="cursor-pointer">{i+1}. {a.heading} {a.text?'✓':''}</summary>
            {(['heading','outline','scene','text'] as const).map(k=><label key={k}>{k}<textarea rows={k==='text'?10:2} className={field} value={a[k]||''} onChange={e=>setPlan({...plan,parts:plan.parts.map((v,j)=>i===j?{...v,[k]:e.target.value}:v)})}/></label>)}
            {a.image&&<img src={a.image} alt={a.scene}/>}
          </details>)}
          <p className="text-sm">Review the plan before building. Only missing text and images will be generated.</p>
          <div className="flex flex-wrap gap-2">
            <button className={button} onClick={()=>run('save')}>Save edits</button>
            {!complete?<button disabled={!password} className={button} onClick={()=>run('build')}>Build / resume edition</button>:
            <button className={button} onClick={()=>{
              const link=document.createElement('a')
              link.href=URL.createObjectURL(new Blob([edition(book,brief,plan)],{type:'text/html'}))
              link.download=book.id+'-edition.html';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),60000)
            }}>Download illustrated HTML · Print to PDF</button>}
            {complete&&<>
              <button className={button} onClick={()=>publish('epub')}>EPUB</button>
              <label>Paper thickness per page (inches)<input className={field} type="number" step="any" value={stock} onChange={e=>setStock(Number(e.target.value))}/></label>
              <button disabled={!(stock>0&&stock<.02)} className={button} onClick={()=>publish('zip')}>Paperback PDFs · interior + wrap</button>
              <p className="text-xs">Confirm thickness with your printer. The wrap has ⅛ inch bleed and a blank spine. Check minimum page count, source accuracy and print proof before publication.</p>
            </>}
            <button onClick={()=>{if(confirm('Erase this draft and all generated artwork?'))void run('reset')}}>Start over</button>
          </div>
        </>}
      </fieldset>
      <p role="status" className="sticky bottom-0 bg-[#FFFAEF] font-bold">{busy||error}</p>
    </dialog>
  </>
}
