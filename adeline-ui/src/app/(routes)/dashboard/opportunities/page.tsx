'use client';

import { FormEvent, useEffect, useRef, useState } from 'react';
import { useStudent } from '@/lib/useStudent';
import styles from '@/components/nav/sites-dashboard.module.css';

type Scope = 'LOCAL' | 'STATE' | 'NATIONAL';
type Opportunity = {
  id: string; title: string; url: string; source: string; scope: Scope;
  category: string; location: string; grades: string; description: string;
  deadline?: string | null; verification_status: 'LIVE_SOURCE' | 'DIRECTORY';
  parent_review_required: boolean;
};

const CATEGORIES = [
  ['', 'Everything'],
  ['AGRICULTURE', 'Agriculture & animals'],
  ['GRANTS', 'Grants & sponsorships'],
  ['LEADERSHIP', 'Leadership & civics'],
  ['TRAINING', 'Training & certifications'],
  ['INTERNSHIP', 'Internships & apprenticeships'],
  ['SERVICE', 'Community service'],
  ['BUSINESS', 'Entrepreneurship'],
  ['PERFORMANCE', 'Auditions & performance'],
  ['CLUBS', 'Clubs & camps'],
  ['ACADEMIC', 'Academic competitions'],
  ['SCIENCE_MATH', 'Science & math'],
  ['ART_DESIGN', 'Art & design'],
  ['WRITING_POETRY', 'Writing & poetry'],
  ['SCHOLARSHIP', 'Scholarships'],
  ['PAID_WORK', 'Paid work'],
] as const;

type Saved = Record<string, { item: Opportunity; stage: string }>;
const stages = ['Saved', 'Preparing', 'Parent review', 'Applied', 'Awarded', 'Completed'];

export default function OpportunitiesPage() {
  const { student, loading } = useStudent();
  if (loading) return <p>Loading profile…</p>;
  return <Scout key={student?.id} storageKey={student?.id ? 'scout:v1:' + student.id : ''} interests={Array.isArray(student?.interests) ? student.interests.filter(i => typeof i === 'string') : []} />;
}

function Scout({ storageKey, interests }: { storageKey: string; interests: string[] }) {
  const active = useRef<AbortController | null>(null);
  const [saved, setSaved] = useState<Saved>({});
  const [tracking, setTracking] = useState(false);
  const [storageError, setStorageError] = useState(false);
  const [grade, setGrade] = useState<number>();
  function track(item: Opportunity, stage: string) {
    const next = { ...saved };
    if (stage) next[item.url] = { item, stage };
    else delete next[item.url];
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      setSaved(next);
      setStorageError(false);
    } catch { setStorageError(true); }
  }
  function matches(item: Opportunity) {
    const words = new Set((item.title + ' ' + item.description).toLowerCase().match(/[a-z0-9-]+/g));
    return interests.filter(i => i.toLowerCase().split(/\W+/).some(w => w.length > 2 && !['and','the','for'].includes(w) && words.has(w)));
  }
  const [location, setLocation] = useState('');

  const [category, setCategory] = useState('');
  const [items, setItems] = useState<Opportunity[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [safetyNote, setSafetyNote] = useState('');

  async function load(nextLocation: string, focus: string) {
    active.current?.abort();
    const request = new AbortController();
    active.current = request;
    setTracking(false);
    setCategory(focus);
    setLoading(true); setError('');
    try {
      const params = new URLSearchParams();
      if (focus) params.set("category", focus);
      if (nextLocation.trim()) params.set('location', nextLocation.trim());
      const response = await fetch(`/brain/api/opportunities${params.size ? `?${params}` : ''}`, { signal: request.signal, credentials: 'include', cache: 'no-store' });
      if (!response.ok) throw new Error(response.status === 401 ? 'Please sign in again.' : 'Opportunities could not be loaded.');
      const data = await response.json();
      if (request.signal.aborted) return;
      setGrade(data.profile?.grade);
      setItems(data.opportunities ?? []);
      setSafetyNote(data.safety_note ?? '');
      if (!nextLocation) setLocation(prev => prev || data.profile?.location || "");
    } catch (reason) {
      if (request.signal.aborted) return;
      setError(reason instanceof Error ? reason.message : 'Opportunities could not be loaded.');
    } finally { if (!request.signal.aborted) setLoading(false); }
  }

  useEffect(() => {
    if (storageKey) {
      try { setSaved(JSON.parse(localStorage.getItem(storageKey) || '{}') ?? {}); }
      catch { setStorageError(true); }
    }
    void load('', '');
    return () => active.current?.abort();
  }, [storageKey]);

  const filtered = tracking ? Object.values(saved).map(s => s.item).filter(i => i?.url?.startsWith('https://'))
    : [...items].sort((a,b) => matches(b).length - matches(a).length);

  function submit(event: FormEvent) {
    event.preventDefault();
    void load(location.trim(), category);
  }

  return (
    <div className={styles.todayWorkspace}>
      <header className={styles.todayTitle}>
        <h1>Opportunities</h1>
        <span>Contests, scholarships, challenges, and real-world openings that homeschool families may not otherwise hear about.</span>
      </header>

      <form onSubmit={submit} className="mb-5 flex flex-wrap gap-2 rounded-2xl border border-[#d8ccb8] bg-white p-4">
        <label className="min-w-[220px] flex-1 text-sm font-bold text-[#294c35]">City, county, or ZIP
          <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Nowata County, Oklahoma" className="mt-1 w-full rounded-xl border border-[#d8ccb8] px-3 py-2 font-normal" />
        </label>
        <button className="self-end rounded-xl bg-[#294c35] px-5 py-2.5 font-bold text-white" type="submit">Search</button>
      </form>

      <div className="mb-5 flex flex-wrap gap-2" aria-label="Opportunity categories">
        {CATEGORIES.filter(([v]) => v !== "PAID_WORK" || (grade ?? 0) >= 9).map(([value, label]) => <button key={label} type="button" aria-pressed={!tracking && category === value} onClick={() => void load(location, value)} className={`rounded-full border px-3 py-2 text-xs font-bold ${!tracking && category === value ? 'border-[#294c35] bg-[#294c35] text-white' : 'border-[#d8ccb8] bg-white text-[#294c35]'}`}>{label}</button>)}
      </div>

      {storageKey && <div className="mb-4 text-sm">
        <button className="font-bold underline" onClick={() => setTracking(!tracking)}>{tracking ? 'Back to search' : 'My applications (' + Object.keys(saved).length + ')'}</button>
        <p>Saved in this browser only. Recheck saved deadlines with the organizer.</p>
        {storageError && <p role="alert">Browser storage unavailable. Your changes may not be saved.</p>}
      </div>}
      {!tracking && <p className="mb-3 text-sm">Grouped by search area. Distance and eligibility are unconfirmed. {interests.length > 0 && 'Interest matches appear first in each group.'}</p>}
      {safetyNote && <p className="mb-5 rounded-xl bg-[#fff4df] p-3 text-sm text-[#71440d]">Parent check: {safetyNote}</p>}
      {!tracking && loading && <p className={styles.loading}>Adeline is searching for leads…</p>}
      {!tracking && error && <p className={styles.error} role="alert">{error}</p>}

      {(tracking || (!loading && !error)) && (['LOCAL', 'STATE', 'NATIONAL'] as Scope[]).map((scope) => {
        const group = filtered.filter((item) => item.scope === scope);
        if (!group.length) return null;
        return <section key={scope} className="mb-7">
          <h2 className="mb-3 font-serif text-2xl text-[#294c35]">{scope === 'LOCAL' ? 'Local search' : scope === 'STATE' ? 'State search' : 'National'}</h2>
          <div className="grid gap-3 lg:grid-cols-2">
            {group.map((item) => <article key={item.id} className="rounded-2xl border border-[#d8ccb8] bg-white p-4 shadow-sm">
              <div className="mb-2 flex flex-wrap gap-2 text-[10px] font-bold uppercase tracking-wide text-[#8a5a25]"><span>{item.category.replace(/_/g, ' ')}</span><span>·</span><span>{item.verification_status === 'LIVE_SOURCE' ? 'Search lead · unverified' : 'Directory · browse programs'}</span></div>
              <h3 className="text-lg font-bold text-[#294c35]">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-[#294c35]/80">{item.description}</p>
              <p className="mt-3 text-xs text-[#294c35]/65">Eligibility unverified{item.deadline ? ` · Possible deadline: ${item.deadline}` : ' · Check the current deadline'}</p>
              {item.parent_review_required && <p className="mt-2 text-xs font-bold text-[#9a3e20]">Parent review required before applying</p>}
              {!!matches(item).length && <p className="my-2 text-sm text-[#294c35]">Matches your interests in {matches(item).join(', ')}</p>}
              {storageKey && <label className="mt-3 block text-sm">Application progress
                <select className="ml-2 rounded border p-2" value={saved[item.url]?.stage ?? ''} onChange={e => track(item, e.target.value)}>
                  <option value="">{saved[item.url] ? 'Remove from list' : 'Choose to save'}</option>
                  {stages.map(stage => <option key={stage}>{stage}</option>)}
                </select>
              </label>}
              <a href={item.url} target="_blank" rel="noopener noreferrer" className="mt-3 inline-flex rounded-lg bg-[#bd6809] px-3 py-2 text-xs font-bold text-white">Open {item.source} ↗</a>
            </article>)}
          </div>
        </section>;
      })}
      {(tracking || (!loading && !error)) && !filtered.length && <p className="rounded-2xl border border-[#d8ccb8] bg-white p-5 text-[#294c35]">{tracking ? 'Choose Saved on any result to start your list.' : 'No leads returned. Search may be temporarily unavailable. Try a different area or category.'}</p>}
    </div>
  );
}
