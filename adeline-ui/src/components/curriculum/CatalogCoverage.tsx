'use client';
import { useState } from 'react';
import { getCatalogCoverage, type CatalogCoverage as Report } from '@/lib/curriculum-client';

export default function CatalogCoverage() {
  const [data,setData] = useState<Report|null>(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState(false);
  async function load() {
    setBusy(true);setError(false);
    try {setData(await getCatalogCoverage());}
    catch {setError(true);}
    finally {setBusy(false);}
  }
  return <details className="mt-5 rounded-2xl border border-[#dfd4bd] bg-[#fffdf7] p-4" onToggle={event=>{
    if(event.currentTarget.open&&!data&&!busy&&!error)void load();
  }}>
    <summary className="cursor-pointer font-semibold">Curriculum coverage and gaps</summary>
    {busy&&<p role="status" className="mt-3">Checking curriculum catalog…</p>}
    {error&&<p role="alert" className="mt-3">Coverage could not be loaded. <button className="min-h-11 underline" onClick={()=>void load()}>Try again</button></p>}
    {data&&<div className="mt-3 space-y-4">
      <p className="text-sm">{data.scope}</p>
      <p className="text-sm">{data.dangling_reviewed_edges} reviewed prerequisite references without catalog endpoints. {Object.values(data.unallocated_or_unknown_track).reduce((sum,n)=>sum+n,0)} terminal entries lack a valid grade or track allocation.</p>
      {data.source_baseline&&<section className="rounded-xl border p-3">
        <h3 className="font-semibold">Reviewed primary-source baseline</h3>
        {!data.source_baseline.available?<p className="text-sm">The shipped source baseline is unavailable. Completeness cannot be assessed.</p>:<>
          <p className="mt-2 text-sm">{data.source_baseline.present.toLocaleString()} of {data.source_baseline.expected.toLocaleString()} exact reviewed objective IDs present; {data.source_baseline.missing} missing, {data.source_baseline.allocation_differences} grade or track differences.</p>
          <p className="mt-1 text-sm">{data.source_baseline.scope}</p>
          {data.source_baseline.present_status&&<dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-sm">
            <dt>Assignable with source metadata</dt><dd>{data.source_baseline.present_status.assignable_with_source_metadata}</dd>
            <dt>Assignable but missing source metadata</dt><dd>{data.source_baseline.present_status.assignable_missing_source_metadata}</dd>
            <dt>Nonterminal containers</dt><dd>{data.source_baseline.present_status.nonterminal}</dd>
            <dt>Invalid grade or track</dt><dd>{data.source_baseline.present_status.invalid_allocation}</dd>
            <dt>Not assignable under current review</dt><dd>{data.source_baseline.present_status.not_assignable}</dd>
          </dl>}
          {data.source_baseline.sample_present_status_ids&&([
            ['Missing source metadata ID examples', data.source_baseline.sample_present_status_ids.assignable_missing_source_metadata],
            ['Invalid allocation ID examples', data.source_baseline.sample_present_status_ids.invalid_allocation],
            ['Nonassignable objective ID examples', data.source_baseline.sample_present_status_ids.not_assignable],
          ] as const).map(([label,ids])=>ids.length>0&&<details key={label} className="mt-2"><summary>{label}</summary><ul className="break-all text-sm">{ids.map(id=><li key={id}>{id}</li>)}</ul></details>)}
          <ul className="mt-2 text-sm">{data.source_baseline.subjects.map(s=><li key={s.subject}>{s.subject}: {s.present}/{s.expected} present; {s.missing} missing; {s.allocation_differences} allocation differences</li>)}</ul>
          {data.source_baseline.sample_missing_ids.length>0&&<details className="mt-2"><summary>Missing objective ID examples</summary><ul className="break-all text-sm">{data.source_baseline.sample_missing_ids.map(id=><li key={id}>{id}</li>)}</ul></details>}
          {data.source_baseline.sample_changed_ids.length>0&&<details className="mt-2"><summary>Allocation difference ID examples</summary><ul className="break-all text-sm">{data.source_baseline.sample_changed_ids.map(id=><li key={id}>{id}</li>)}</ul></details>}
        </>}
      </section>}
      {data.tracks.map(track=><details key={track.id} className="rounded-xl border p-3">
        <summary className="cursor-pointer font-semibold">{track.title} · {track.grades.filter(g=>g.no_allocated_objective).length} of 14 levels without allocated topics</summary>
        <p className="mt-2 text-sm">{track.flexible_concepts} flexible-level concepts are not counted toward any grade.</p>
        <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label={track.title+' grade allocations'}>
          <table className="w-full min-w-[42rem] text-left text-sm"><thead><tr className="border-b">
            {['Level','Published','Subskills','Contextual','Local','Not assignable','Source gaps'].map(label=><th key={label} scope="col" className="p-2">{label}</th>)}
          </tr></thead><tbody>{track.grades.map(g=><tr key={g.grade} className="border-b">
            <th scope="row" className="p-2">{g.label}{g.no_allocated_objective&&<span className="block text-xs font-normal text-[#815517]">No allocation</span>}</th>
            {[g.published,g.subskills,g.contextual,g.local,g.not_assignable,g.missing_source_metadata].map((n,i)=><td key={i} className="p-2 tabular-nums">{n}</td>)}
          </tr>)}</tbody></table>
        </div>
      </details>)}
    </div>}
  </details>;
}
