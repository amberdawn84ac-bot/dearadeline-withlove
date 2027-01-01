'use client';

import { accountFetch } from '@/lib/account-session';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { BookOpen, Loader2 } from 'lucide-react';
import { useStudent } from '@/lib/useStudent';
import { dailyBreadReading } from '@/lib/daily-bread-source';

interface DailyBread {
  forDate: string;
  verse: string;
  reference: string;
  original: string;
  originalMeaning: string;
  translationNote?: string;
  context: string;
  lessonTitle: string;
  bigIdea: string;
  readTogether: string[];
  familyDiscussion: string[];
  prayer: string;
  creditConnections: string[];
  portfolioEvidence: string[];
  originalText?: string;
  originalVersion?: string;
  sourceVersion?: string;
  sourceUrl?: string;
  isFoxTranslation?: boolean;
  sourceTranslation?: string;
  translationLabel?: string;
}

interface DeepDive {
  fox_text?: string;
  hebrew_text?: string;
  original_version?: string;
  is_fox: boolean;
  direct_translation?: string;
  source_version?: string;
  sefaria_url?: string;
  sections: Array<{ heading: string; content: string }>;
}

async function loadDeepDive(daily: DailyBread, gradeLevel: string): Promise<DeepDive> {
  const response = await accountFetch('/brain/daily-bread/deep-dive', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      reference: daily.reference,
      original: daily.original,
      original_meaning: daily.originalMeaning,
      context: daily.context,
      grade_level: gradeLevel,
    }),
  });
  if (!response.ok) throw new Error('The deep-dive study could not load.');
  return response.json();
}

export default function DailyBreadLessonPage() {
  const { student, parent } = useStudent();
  const identity = parent?.id ?? student?.id;
  const gradeLevel = student?.gradeLevel;
  const isFamily = Boolean(parent);
  const [bread, setBread] = useState<DailyBread | null>(null);
  const [study, setStudy] = useState<DeepDive | null>(null);
  const [error, setError] = useState('');
  const [deepLoading, setDeepLoading] = useState(false);

  useEffect(() => {
    if (!identity) return;
    let cancelled = false;
    void (async () => {
      try {
        const dailyResponse = await accountFetch('/brain/daily-bread', { cache: 'no-store' });
        if (!dailyResponse.ok) throw new Error('Today’s Daily Bread could not load.');
        const daily: DailyBread = await dailyResponse.json();
        if (cancelled) return;
        setBread(daily);
        // Parents can read the shared family passage without choosing a
        // learner or invoking another provider request. Deep-dive is explicit
        // for a mixed-age household. Preserve the learner's existing behavior.
        if (isFamily || !gradeLevel) return;
        setDeepLoading(true);
        const deep = await loadDeepDive(daily, gradeLevel);
        if (!cancelled) setStudy(deep);
      } catch (reason) {
        if (!cancelled) setError(reason instanceof Error ? reason.message : 'Daily Bread could not load.');
      } finally {
        if (!cancelled) setDeepLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [identity, gradeLevel, isFamily]);

  async function startFamilyStudy() {
    if (!isFamily || !bread || deepLoading) return;
    setError('');
    setDeepLoading(true);
    try {
      setStudy(await loadDeepDive(bread, 'family'));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Daily Bread could not load.');
    } finally {
      setDeepLoading(false);
    }
  }

  if (!bread && !error) return <div role="status" className="flex min-h-80 items-center justify-center gap-3 text-[#2F4731]/60"><Loader2 className="h-5 w-5 animate-spin" /> Opening today&apos;s Bible lesson…</div>;
  if (error && !bread) return <div role="alert" className="rounded-2xl bg-red-50 p-6 text-red-700">{error}</div>;

  const reading = dailyBreadReading(bread, study);
  const completedSections = study?.sections?.filter(section => section.content.trim() && !section.content.trim().startsWith('Compare named translations with the source wording.')) || [];
  return bread && <div className="mx-auto max-w-4xl space-y-6 pb-16">
    <Link href={isFamily ? "/dashboard/parent" : "/dashboard"} className="inline-flex text-sm font-bold text-[#2F4731]">← Back to today</Link>
    <header className="rounded-[28px] border border-[#E7DAC3] bg-[#FFFDF5] p-7 md:p-10">
      <div className="flex items-center gap-3 text-[#BD6809]"><BookOpen className="h-5 w-5" /><span className="text-xs font-black uppercase tracking-[.18em]">Daily Bread · Family Bible Lesson</span></div>
      <h1 className="mt-4 text-4xl text-[#2F4731]" style={{ fontFamily: 'var(--font-emilys-candy), cursive' }}>{bread.lessonTitle}</h1>
      <p className="mt-3 text-lg font-semibold leading-7 text-[#2F4731]/75">{bread.bigIdea}</p>
      <p className="mt-2 font-bold text-[#BD6809]">{bread.reference}</p>
      {(study?.sefaria_url || bread.sourceUrl) && <a href={study?.sefaria_url || bread.sourceUrl} target="_blank" rel="noreferrer" className="mt-3 inline-flex text-xs font-semibold text-[#2F4731]/60 underline">Source record via Sefaria ↗</a>}
    </header>

    {reading.hebrew ? <section className="rounded-2xl border border-[#E7DAC3] bg-white p-6"><p className="text-xs font-black uppercase tracking-wide text-[#BD6809]">Source text · Hebrew</p><p lang="he" dir="rtl" className="mt-3 whitespace-pre-line text-2xl leading-10 text-[#2F4731]">{reading.hebrew}</p>{reading.hebrewVersion && <p className="mt-3 text-xs text-[#2F4731]/55">Source edition: {reading.hebrewVersion}</p>}</section> : <div role="status" className="rounded-2xl bg-amber-50 p-5 text-sm text-amber-800">The Hebrew source is unavailable in this lesson. {reading.passage && 'The available published translation is labeled below.'}</div>}

    <section className="rounded-2xl border border-[#E7DAC3] bg-white p-6"><p className="text-xs font-black uppercase tracking-wide text-[#BD6809]">{reading.label}</p>{reading.passage ? <blockquote className="mt-3 border-l-4 border-[#BD6809] pl-5 whitespace-pre-line text-lg leading-8 text-[#2F4731]">“{reading.passage}”</blockquote> : <p role="status" className="mt-3 text-sm leading-6 text-[#2F4731]">{reading.message}</p>}{reading.passage && !reading.foxComparison && reading.label === 'Everett Fox published translation' && <p className="mt-3 text-xs text-[#2F4731]/55">Published translation: {reading.foxVersion}.</p>}</section>

    {reading.foxComparison && <section className="rounded-2xl border border-[#E7DAC3] bg-[#FFFDF5] p-6"><p className="text-xs font-black uppercase tracking-wide text-[#BD6809]">Everett Fox comparison</p><p className="mt-3 whitespace-pre-line text-base leading-7 text-[#2F4731]">{reading.foxComparison}</p><p className="mt-3 text-xs text-[#2F4731]/55">Published translation: {reading.foxVersion}.</p></section>}

    <section className="grid gap-4 md:grid-cols-2">
      <article className="rounded-2xl border border-[#E7DAC3] bg-white p-6"><p className="text-xs font-black uppercase text-[#BD6809]">Key word</p><h2 className="mt-2 text-xl font-bold text-[#2F4731]">{bread.original}</h2><p className="mt-3 text-sm leading-6 text-[#2F4731]/70">{bread.originalMeaning}</p></article>
      <article className="rounded-2xl border border-[#E7DAC3] bg-white p-6"><p className="text-xs font-black uppercase text-[#BD6809]">Context</p><p className="mt-3 text-sm leading-6 text-[#2F4731]/70">{bread.context}</p>{bread.translationNote && <p className="mt-3 text-sm italic leading-6 text-[#2F4731]/60">{bread.translationNote}</p>}</article>
    </section>

    {study ? (completedSections.length ? <section className="space-y-4">{completedSections.map((section) => <article key={section.heading} className="rounded-2xl border border-[#E7DAC3] bg-white p-6"><h2 className="text-2xl font-bold text-[#2F4731]">{section.heading}</h2><p className="mt-3 whitespace-pre-line text-sm leading-7 text-[#2F4731]/75">{section.content}</p></article>)}</section> : <div role="status" className="rounded-2xl bg-amber-50 p-5 text-sm text-amber-800">The deeper study is temporarily unavailable. Use the sourced passage when available and the family reading references below.</div>) : deepLoading ? <div role="status" className="flex items-center gap-3 rounded-2xl bg-[#FFF8EC] p-5 text-sm text-[#2F4731]/65"><Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Building the deeper study from the source text…</div> : isFamily ? <section className="rounded-2xl border border-[#E7DAC3] bg-[#FFFDF5] p-6">
      {error && <p role="alert" className="mb-3 text-sm text-amber-800">{error} The family passage remains available.</p>}
      <button type="button" onClick={() => void startFamilyStudy()} className="min-h-11 rounded-lg bg-[#2F4731] px-4 py-3 text-sm font-bold text-white">{error ? 'Retry family deep dive' : 'Start family deep dive'}</button>
      <p className="mt-2 text-sm text-[#2F4731]/70">Explore the source and context together across ages.</p>
    </section> : error ? <div role="alert" className="rounded-2xl bg-amber-50 p-5 text-sm text-amber-800">{error} The sourced passage and family lesson are still available below.</div> : <div role="status" className="flex items-center gap-3 rounded-2xl bg-[#FFF8EC] p-5 text-sm text-[#2F4731]/65"><Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Building the deeper study from the source text…</div>}

    <section className="rounded-2xl border border-[#E7DAC3] bg-[#FFFDF5] p-6"><h2 className="text-2xl font-bold text-[#2F4731]">Read and discuss together</h2><ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-[#2F4731]/75">{bread.readTogether.map((item) => <li key={item}>{item}</li>)}</ul><ol className="mt-5 list-decimal space-y-3 pl-5 text-sm text-[#2F4731]/75">{bread.familyDiscussion.map((item) => <li key={item}>{item}</li>)}</ol></section>
    <section className="rounded-2xl border border-[#E7DAC3] bg-white p-6"><p className="text-xs font-black uppercase text-[#BD6809]">Portfolio and credit</p><p className="mt-2 text-sm font-bold text-[#2F4731]">{bread.creditConnections.map((track) => track.replace(/_/g, ' ')).join(' · ')}</p><ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-[#2F4731]/70">{bread.portfolioEvidence.map((item) => <li key={item}>{item}</li>)}</ul></section>
  </div>;
}
