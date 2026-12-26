'use client';

import { useEffect, useRef, useState } from 'react';
import { ClassroomRequestError, saveClassroomDraft } from '@/lib/classroom-client';
import type { ClassroomDrafts, ClassroomDraftSlot, ClassroomDraftValue, DraftChannel } from '@/lib/classroom-client';

type Content = Omit<ClassroomDraftValue, 'submission_key'>;
type Editor = {
  scene: string; channel: DraftChannel; ack: ClassroomDraftSlot; desired: ClassroomDraftValue | null;
  timer?: ReturnType<typeof setTimeout>; active?: Promise<void>; error?: 'conflict' | 'retry';
};

function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') return Object.fromEntries(
    Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([key, child]) => [key, canonical(child)]),
  );
  return value;
}
const equal = (a: unknown, b: unknown) => JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));
const sameContent = (a: ClassroomDraftValue | null, b: Content) => !!a &&
  a.text === b.text && a.base_submission_key === b.base_submission_key && equal(a.activity, b.activity);

// One independent serial queue per learner/classroom/scene/channel. Nothing
// containing a learner's draft is written to shared browser storage.
export default function useClassroomDrafts(student: string, item: string, initial?: ClassroomDrafts) {
  const enabled = initial !== undefined;
  const slots = useRef(new Map<string, Editor>());
  const mounted = useRef(true);
  const [, redraw] = useState(0);
  const notify = () => { if (mounted.current) redraw(n => n + 1); };
  function slot(scene: string, channel: DraftChannel) {
    const id = JSON.stringify([scene, channel]);
    let entry = slots.current.get(id);
    if (!entry) {
      const ack = initial?.[scene]?.[channel] ?? { revision: 0, value: null };
      entry = { scene, channel, ack, desired: ack.value };
      slots.current.set(id, entry);
    }
    return entry;
  }
  async function sync(entry: Editor): Promise<ClassroomDraftSlot> {
    if (entry.timer) { clearTimeout(entry.timer); entry.timer = undefined; }
    if (entry.error === 'conflict') throw new Error('Your draft changed on another device. Reopen the saved classroom before submitting.');
    while (entry.active || !equal(entry.ack.value, entry.desired)) {
      if (!entry.active) {
        const value = entry.desired;
        entry.error = undefined;
        entry.active = saveClassroomDraft(student, item, entry.scene, entry.channel, entry.ack.revision, value).then(
          receipt => { entry.ack = receipt; },
          reason => {
            entry.error = reason instanceof ClassroomRequestError && reason.status === 409 ? 'conflict' : 'retry';
            throw reason;
          },
        ).finally(() => { entry.active = undefined; notify(); });
        notify();
      }
      await entry.active;
    }
    return entry.ack;
  }
  function edit(scene: string, channel: DraftChannel, content: Content | null) {
    if (!enabled) return;
    const entry = slot(scene, channel);
    if (content && sameContent(entry.desired, content) || !content && !entry.desired) return;
    entry.desired = content ? { ...content, submission_key: crypto.randomUUID() } : null;
    // A failed network write may be retried after another input. A conflict
    // never auto-rebases to another device's revision.
    if (entry.error !== 'conflict') {
      entry.error = undefined;
      if (entry.timer) clearTimeout(entry.timer);
      entry.timer = setTimeout(() => { void sync(entry).catch(() => {}); }, 350);
    }
    notify();
  }
  async function flush(scene: string, channel: DraftChannel, content: Content) {
    edit(scene, channel, content);
    const entry = slot(scene, channel);
    const receipt = await sync(entry);
    if (!receipt.value || !sameContent(receipt.value, content)) throw new Error('Your draft changed while saving. Please try again.');
    return receipt;
  }
  function submitted(scene: string, channel: DraftChannel, receipt: ClassroomDraftSlot) {
    const entry = slot(scene, channel);
    // The server turns a matching submission into a revisioned tombstone.
    if (receipt.value?.submission_key !== entry.desired?.submission_key) return;
    entry.ack = { revision: receipt.revision + 1, value: null };
    entry.desired = null;
    entry.error = undefined;
    notify();
  }
  function retry() {
    for (const entry of slots.current.values()) {
      if (entry.error === 'retry') void sync(entry).catch(() => {});
    }
  }
  function pending(entry: Editor) { return !!entry.active || !equal(entry.ack.value, entry.desired); }
  useEffect(() => {
    mounted.current = true;
    // Flush the final debounced edit when a learner navigates away; the
    // request uses keepalive, with active-cookie authorization on the server.
    const flushPending = () => {
      for (const entry of slots.current.values()) {
        if (pending(entry) && !entry.error) void sync(entry).catch(() => {});
      }
    };
    window.addEventListener('pagehide', flushPending);
    return () => { mounted.current = false; window.removeEventListener('pagehide', flushPending); flushPending(); };
    // Each controller is mounted by learner and classroom identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [student, item]);
  const entries = [...slots.current.values()];
  return {
    enabled, edit, flush, submitted, retry,
    value: (scene: string, channel: DraftChannel) => enabled ? slot(scene, channel).desired : null,
    pending: entries.some(pending),
    conflict: entries.some(entry => entry.error === 'conflict'),
    failed: entries.some(entry => entry.error === 'retry'),
  };
}
