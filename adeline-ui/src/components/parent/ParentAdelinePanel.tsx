'use client';

import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { Loader2, MessageCircle, Send, Sparkles } from 'lucide-react';
import { askParentAdeline, getParentAdelineHistory, type ParentChatRecord } from '@/lib/parent-client';

const STARTERS = [
  'What has everyone been learning lately?',
  'What could we do together this weekend?',
  'Where is each child making progress?',
  'Give us a meaningful low-cost family project.',
];

export function ParentAdelinePanel({onPlanDirection}:{onPlanDirection?:(text:string)=>void}={}) {
  const [turns, setTurns] = useState<ParentChatRecord[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [historyReady, setHistoryReady] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [hasMore, setHasMore] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const skipAutoScroll = useRef(false);

  const loadHistory = useCallback(async (before?: string) => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const page = await getParentAdelineHistory(before);
      if (before) skipAutoScroll.current = true;
      setTurns(current => {
        if (!before) return page.turns;
        const existing = new Set(current.map(turn => turn.submission_key));
        return [...page.turns.filter(turn => !existing.has(turn.submission_key)), ...current];
      });
      setHasMore(page.has_more);
      setHistoryReady(true);
    } catch (caught) {
      setHistoryError(caught instanceof Error ? caught.message : 'Could not load saved messages.');
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => { void loadHistory(); }, [loadHistory]);

  useEffect(() => {
    if (skipAutoScroll.current) {
      skipAutoScroll.current = false;
      return;
    }
    const viewport = scrollRef.current;
    if (viewport) viewport.scrollTop = viewport.scrollHeight;
  }, [turns]);

  async function ask(message: string, retryKey?: string) {
    const clean = message.trim();
    if (!clean || busy.current || !historyReady || historyLoading) return;
    busy.current = true;
    const submissionKey = retryKey ?? crypto.randomUUID();
    if (!retryKey) {
      setTurns(current => [...current, {
        id: '', submission_key: submissionKey, question: clean,
        answer: null, created_at: new Date().toISOString(),
      }]);
      setInput('');
    }
    setLoading(true);
    setError(null);
    try {
      const saved = await askParentAdeline(clean, submissionKey);
      setTurns(current => current.map(turn => turn.submission_key === submissionKey ? saved : turn));
    } catch (caught) {
      // Keep the question and the same idempotency key. A reload restores
      // every question the server accepted, including unanswered ones.
      setError(caught instanceof Error ? caught.message : 'Adeline could not answer just now. Retry your question.');
    } finally {
      busy.current = false;
      setLoading(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void ask(input);
  }

  return (
    <section className="overflow-hidden rounded-[28px] border border-[#CFC1A8] bg-[#294735] text-white shadow-[0_18px_50px_rgba(47,71,49,.12)]">
      <div className="grid gap-8 p-6 sm:p-8 lg:grid-cols-[.8fr_1.2fr]">
        <div>
          <p className="flex items-center gap-2 text-xs font-black uppercase tracking-[.18em] text-[#E8B65A]">
            <Sparkles className="h-4 w-4" /> Parent ↔ Adeline
          </p>
          <h2 className="mt-3 text-3xl font-bold" style={{ fontFamily: 'var(--font-emilys-candy), cursive' }}>
            Ask about the family&rsquo;s learning
          </h2>
          <p className="mt-3 max-w-lg text-sm leading-6 text-white/72">
            This is a parent conversation with family-level context. It is separate from every child&rsquo;s private learning conversation.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            {STARTERS.map((starter) => (
              <button
                key={starter}
                type="button"
                onClick={() => void ask(starter)}
                disabled={loading || !historyReady || historyLoading}
                className="rounded-full border border-white/20 bg-white/8 px-3 py-2 text-left text-xs font-semibold text-white/90 transition hover:border-[#E8B65A] hover:bg-white/12 disabled:opacity-50"
              >
                {starter}
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-2xl bg-[#FFFDF6] p-4 text-[#2F4731] sm:p-5">
          <div className="max-h-72 space-y-3 overflow-y-auto pr-1" aria-live="polite" ref={scrollRef}>
            {historyLoading && !historyReady && (
              <p className="text-sm text-[#2F4731]/60">Loading your saved conversation…</p>
            )}
            {hasMore && (
              <button type="button" disabled={historyLoading || loading} className="text-xs font-bold text-[#BD6809] underline"
                onClick={() => void loadHistory(turns.find(turn => turn.id)?.id)}>
                {historyLoading ? 'Loading…' : 'Load earlier messages'}
              </button>
            )}
            {historyReady && turns.length === 0 && (
              <div className="flex min-h-32 items-center justify-center gap-3 text-center text-sm text-[#2F4731]/55">
                <MessageCircle className="h-6 w-6 text-[#BD6809]" />
                Ask what the family has discovered, what is emerging, or what to try next.
              </div>
            )}
            {turns.map(turn => (
              <div className="space-y-3" key={turn.submission_key}>
                <div className="ml-8 rounded-2xl bg-[#EAD9BB] px-4 py-3 text-sm leading-6">
                  <p className="mb-1 text-[10px] font-black uppercase tracking-[.14em] text-[#2F4731]/45">You</p>
                  <p className="whitespace-pre-wrap">{turn.question}</p>
                </div>
                {turn.answer !== null ? (
                  <div className="mr-8 rounded-2xl border border-[#E7DAC3] bg-white px-4 py-3 text-sm leading-6">
                    <p className="mb-1 text-[10px] font-black uppercase tracking-[.14em] text-[#2F4731]/45">Adeline</p>
                    <p className="whitespace-pre-wrap">{turn.answer}</p>
                    {onPlanDirection&&<button type="button" className="mt-2 min-h-11 text-xs font-bold text-[#2F6542] underline" onClick={()=>onPlanDirection(turn.question)}>Use my question as a weekly planning direction</button>}
                  </div>
                ) : !loading && (
                  <button type="button" className="ml-8 text-xs font-bold text-[#BD6809] underline"
                    disabled={!historyReady || historyLoading}
                    onClick={() => void ask(turn.question, turn.submission_key)}>
                    Retry unanswered question
                  </button>
                )}
              </div>
            ))}
            {loading && (
              <div className="mr-8 flex items-center gap-2 rounded-2xl border border-[#E7DAC3] bg-white px-4 py-3 text-sm text-[#2F4731]/60">
                <Loader2 className="h-4 w-4 animate-spin text-[#BD6809]" /> Adeline is reading the family&rsquo;s learning record…
              </div>
            )}
          </div>
          {historyError && (
            <div className="mt-3 text-xs font-semibold text-[#9A3F4A]" role="alert">
              {historyError}{' '}
              <button type="button" className="underline" disabled={historyLoading || loading}
                onClick={() => void loadHistory(historyReady ? turns.find(turn => turn.id)?.id : undefined)}>Retry</button>
            </div>
          )}
          {error && <p className="mt-3 text-xs font-semibold text-[#9A3F4A]" role="alert">{error}</p>}
          <form onSubmit={submit} className="mt-4 flex gap-2">
            <label htmlFor="parent-adeline-question" className="sr-only">Ask parent-facing Adeline</label>
            <input
              id="parent-adeline-question"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              maxLength={4000}
              placeholder="What would you like to understand?"
              className="min-w-0 flex-1 rounded-xl border border-[#CFC1A8] bg-white px-4 py-3 text-sm outline-none transition focus:border-[#BD6809] focus:ring-2 focus:ring-[#BD6809]/15"
            />
            <button
              type="submit"
              disabled={loading || !historyReady || historyLoading || !input.trim()}
              aria-label="Send question"
              className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-[#BD6809] text-white transition hover:bg-[#9A3F4A] disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </section>
  );
}
