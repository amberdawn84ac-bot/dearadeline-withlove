'use client';
import { useState } from 'react';
import Link from 'next/link';
import {unitApi} from './UnitBuilder';
import {prepareClassroom,getClassroom,type ClassroomRequest, Feedback, reviewClassroomResponse } from '@/lib/classroom-client';

export default function LearningReviewPanel({ feedback, studentId, itemId, track }: { feedback: Feedback; studentId: string; itemId: string; track: string }) {
  const [retriedReview, setReview] = useState<Feedback['assessment']>();
  const review = feedback.assessment ?? retriedReview;
  const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  async function follow(skill:string){
    setBusy(true);setError('');
    try{
      const next=await unitApi<{item:string;request:ClassroomRequest}>('/adaptive/next',{submission:feedback.submission_key,item:itemId,skill});
      if(!await getClassroom(studentId,next.item))await prepareClassroom(studentId,next.item,next.request);
      const params=new URLSearchParams(window.location.search);
      const journey=params.get('journeyReturn')||params.get('unit');
      const links=new URLSearchParams({resume:itemId});
      if(journey&&/^new-[a-zA-Z0-9-]{1,64}$/.test(journey))links.set('journeyReturn',journey);
      window.location.assign('/dashboard/lesson/'+next.item+'?'+links.toString());
    }catch{setError('Your review is saved. Could not open the follow-up. Please retry.');}
    finally{setBusy(false);}
  }
  async function retry() {
    if (!feedback.submission_key) return;
    setBusy(true); setError('');
    try { setReview(await reviewClassroomResponse(studentId, itemId, feedback.submission_key)); }
    catch { setError('Your work is saved. The review is unavailable; try again later.'); }
    finally { setBusy(false); }
  }
  return <section aria-label="Learning review" className="mt-4 space-y-3 rounded-2xl border border-[#bba978] bg-[#fff9ec] p-5">
    <h3 className="font-semibold">What your work shows</h3>
    {review ? <><p>{review.message}</p>{review.findings.map(f => <article key={f.skill_id} className="space-y-2 border-t border-[#d9cfbc] pt-3">
      <p className="font-semibold">{f.result === 'demonstrated' ? 'Demonstrated in this attempt' : f.result === 'developing' ? 'Keep working on this' : 'Needs another look'}</p>
      <p>{f.reasoning}</p><blockquote className="border-l-2 border-[#bba978] pl-3">{f.evidence_quote}</blockquote>
      <div className="rounded-xl bg-white p-3"><b>{f.result==='developing'?'Another way to see it':f.result==='needs_review'?'A question to try':'Take it further'}</b><p className="whitespace-pre-line">{f.next_step}</p></div>
      {!feedback.submission_key ? f.result !== 'demonstrated' && <Link className="inline-flex min-h-11 items-center rounded-xl border px-4" href={`/dashboard/lesson/new-gap-${encodeURIComponent(f.skill_id)}?${new URLSearchParams({ topic: f.next_step.slice(0, 500), target: f.skill_id, track })}`}>Practice this next</Link> : <button className="min-h-11 rounded-xl border px-4" disabled={busy} onClick={()=>void follow(f.skill_id)}>{busy?'Preparing…':f.result==='developing'?'Teach me another way':f.result==='needs_review'?'Try a fresh check':'Apply this somewhere new'}</button>}
    </article>)}</> : <p>{feedback.assessment_pending ? 'Your work is saved. Adeline is reviewing it.' : 'Your work is saved.'}</p>}
    {!review && !feedback.assessment_pending && feedback.submission_key && <button onClick={() => void retry()} disabled={busy} className="min-h-11 rounded-xl border px-4 disabled:opacity-50">{busy ? 'Reviewing your work…' : 'Review my saved work'}</button>}
    {error && <p role="alert">{error}</p>}
    <Link className="inline-flex min-h-11 items-center font-semibold underline" href="/dashboard">Return to my plan</Link>
  </section>;
}
