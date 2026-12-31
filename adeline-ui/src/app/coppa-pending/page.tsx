'use client';

import { FormEvent, useState } from 'react';
import Link from 'next/link';
import { supabase } from '@/lib/supabase';

export default function CoppaPendingPage() {
  const [name, setName] = useState('');
  const [pin, setPin] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState(false);

  async function requestAnotherLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage('');
    setError(false);
    // Match the login page's player-name normalization so families can use
    // the same learner name, including names shorter than three letters.
    const normalized = name.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 20);
    const username = normalized.length >= 3 ? normalized : `${normalized || 'new'}_player`.slice(0, 20);
    try {
      const response = await fetch('/api/student-auth/resend-consent', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, pin }),
        cache: 'no-store',
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || 'Please try again later.');
      setMessage(data.message || 'Check the guardian inbox and allow 15 minutes before requesting another link.');
    } catch {
      setError(true);
      setMessage('The approval link service is temporarily unavailable. Please try again later.');
    } finally {
      setPin('');
      setBusy(false);
    }
  }

  async function requestWithEmailSession() {
    if (busy) return;
    setBusy(true);
    setMessage('');
    setError(false);
    try {
      const { data, error: sessionError } = await supabase.auth.getSession();
      if (sessionError || !data.session) {
        setError(true);
        setMessage('No active email sign-in was found. Use your learner name and PIN if you have one.');
        return;
      }
      // The service verifies this signed-in account and reads its saved
      // guardian contact. The browser cannot supply a replacement contact.
      const response = await fetch('/api/coppa', {
        method: 'POST',
        headers: { Authorization: `Bearer ${data.session.access_token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ studentId: data.session.user.id }),
        cache: 'no-store',
      });
      if (response.status === 429) {
        setMessage('Please wait 15 minutes before requesting another approval link. A previous link may still be valid.');
        return;
      }
      const result = await response.json().catch(() => null);
      if (!response.ok || result?.emailSent !== true) throw new Error('Unable to send');
      setMessage('An approval link was sent to the guardian email on file. Check the inbox and spam folder.');
    } catch {
      setError(true);
      setMessage('Unable to send an approval link. Please wait 15 minutes before trying again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-[#F8F2E7] px-5 py-10 text-[#2F4731]">
      <section className="w-full max-w-lg rounded-[28px] border border-[#D6C7AF] bg-[#FFFDF7] p-8 text-center shadow-[0_18px_50px_rgba(62,50,33,.08)]">
        <p className="text-5xl">✉️</p>
        <h1 className="mt-5 text-3xl font-bold" style={{ fontFamily: 'var(--font-emilys-candy), cursive' }}>Waiting for parent approval</h1>
        <p className="mt-4 text-sm leading-6 text-[#2F4731]/85">If a learner account is awaiting approval, learning access remains closed. Parent or guardian review links expire after 72 hours.</p>
        <p className="mt-3 text-xs leading-5 text-[#2F4731]/75">The parent must read the privacy notice, confirm they are the parent or legal guardian, and actively approve the account.</p>
        <form onSubmit={requestAnotherLink} className="mt-6 grid gap-3 rounded-xl border border-[#D6C7AF] p-4 text-left">
          <h2 className="font-bold">Missing or expired approval link?</h2>
          <p className="text-xs leading-5">Request another link using the learner&rsquo;s sign-in details. A fresh link replaces older links and can be sent only to the guardian email on file.</p>
          <label className="grid gap-1 text-xs font-bold">Learner name
            <input required maxLength={100} autoComplete="username" value={name} onChange={(event) => setName(event.target.value)} className="min-h-[44px] rounded-xl border border-[#CFC1A8] bg-white px-3 text-sm" />
          </label>
          <label className="grid gap-1 text-xs font-bold">4-digit PIN
            <input required type="password" inputMode="numeric" autoComplete="current-password" pattern="[0-9]{4}" maxLength={4} value={pin} onChange={(event) => setPin(event.target.value.replace(/\D/g, '').slice(0, 4))} className="min-h-[44px] rounded-xl border border-[#CFC1A8] bg-white px-3 text-sm" />
          </label>
          <button disabled={busy} type="submit" className="min-h-[44px] rounded-xl bg-[#2F4731] px-4 py-2.5 text-sm font-bold text-white disabled:opacity-60">{busy ? 'Requesting…' : 'Request another approval link'}</button>
        </form>
        <div className="mt-4 grid gap-2 text-sm">
          <p>Started with an email sign-in instead of a learner PIN?</p>
          <button type="button" onClick={requestWithEmailSession} disabled={busy} className="min-h-[44px] rounded-xl border border-[#CFC1A8] bg-white px-4 py-2.5 font-bold disabled:opacity-60">Request using your email sign-in</button>
        </div>
        {message && <p role={error ? 'alert' : 'status'} className="mt-3 text-sm leading-5">{message}</p>}
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link href="/privacy" className="rounded-xl border border-[#CFC1A8] bg-white px-4 py-2.5 text-sm font-bold">Privacy notice</Link>
          <Link href="/login" className="rounded-xl bg-[#2F4731] px-4 py-2.5 text-sm font-bold text-white">Return to sign in</Link>
        </div>
      </section>
    </main>
  );
}

