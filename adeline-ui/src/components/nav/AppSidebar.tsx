'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { useStudent } from '@/lib/useStudent';
import { supabase } from '@/lib/supabase';
import { clearStudentDataCaches } from '@/lib/brain-client';
import { clearAuthCookie } from '@/lib/auth-cookies';
import { accountFetch, publishAccountChange, setActiveAccount, withAuthSessionLock } from '@/lib/account-session';
import styles from './sites-dashboard.module.css';
import { dailyBreadReading, type DailyBreadSource } from '@/lib/daily-bread-source';

const NAV_ITEMS = [
  ['☀', 'Today', '/dashboard'],
  ['❦', 'Daily Bread', '/dashboard/daily-bread'],
  ['◇', 'My Journeys', '/dashboard/journeys'],
  ['▥', 'Explore', '/dashboard/explore'],
  ['☷', 'Curriculum Library', '/dashboard/library'],
  ['☕', 'Family Room', '/dashboard/family'],
  ['⚒', 'Project Workshop', '/dashboard/projects'],
  ['▧', 'Portfolio', '/dashboard/portfolio'],
  ['▤', 'Reading Nook', '/dashboard/reading-nook'],
  ['☆', 'Opportunities', '/dashboard/opportunities'],
  ['⚙', 'Settings', '/dashboard/settings'],
] as const;

export function AppSidebar({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { student, parent } = useStudent();
  const today = parent ? '/dashboard/parent' : '/dashboard';
  const [profileOpen, setProfileOpen] = useState(false);
  const profileButton = useRef<HTMLButtonElement>(null);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState('');
  const [dailyBread, setDailyBread] = useState<(DailyBreadSource & { reference: string; bigIdea: string }) | null>(null);

  useEffect(() => {
    let cancelled = false;
    void accountFetch(`/brain/daily-bread?day=${new Date().toLocaleDateString('en-CA')}`, { cache: 'no-store' })
      .then((response) => response.ok ? response.json() : null)
      .then((data) => { if (!cancelled && data?.verse) setDailyBread(data); })
      .catch(() => undefined);
    return () => { cancelled = true; };
  }, []);

  const reading = dailyBreadReading(dailyBread);
  const initial = ((parent?.name || student?.name)?.trim()?.[0] || 'A').toUpperCase();

  const isActive = (href: string) => {
    const clean = href.split('#')[0];
    if (clean === today) return pathname === '/dashboard' || pathname === today;
    if (clean === '/dashboard/explore' && pathname === '/dashboard/spaces') return true;
    return pathname === clean || pathname.startsWith(`${clean}/`);
  };

  function closeProfileOnEscape(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== 'Escape' || !profileOpen) return;
    event.preventDefault();
    setProfileOpen(false);
    profileButton.current?.focus();
  }

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setSignOutError('');
    setActiveAccount(null);
    clearStudentDataCaches();
    try {
      await withAuthSessionLock(async () => {
        // Clear the remembered parent session first, so a failed logout cannot
        // silently re-bootstrap it after the shared cookie has been deleted.
        const { error } = await supabase.auth.signOut({ scope: 'local' });
        if (error) throw error;
        await clearAuthCookie();
      });
      publishAccountChange();
      window.location.replace('/login');
    } catch {
      setSignOutError('Sign-out could not be confirmed. Please try again.');
      setSigningOut(false);
      setActiveAccount(parent ? { id: parent.id, role: 'PARENT' } : student ? { id: student.id, role: 'STUDENT' } : null);
    }
  }

  return (
    <div className={styles.shell}>
      <a href="#dashboard-main" className={styles.skipLink}>Skip to main content</a>
      <header className={styles.header}>
        <Link href={today} className={styles.brand}>Dear Adeline</Link>
        <div className={styles.profileWrap}>
          <button
            type="button"
            ref={profileButton}
            className={styles.profileButton}
            onKeyDown={closeProfileOnEscape}
            onClick={() => setProfileOpen((open) => !open)}
            aria-label={parent ? 'Parent profile' : student ? 'Student profile' : 'Account'}
            aria-expanded={profileOpen}
            aria-controls={profileOpen ? 'dashboard-account-actions' : undefined}
          >
            {initial}
          </button>
          {profileOpen && (
            <div className={styles.profileMenu} id="dashboard-account-actions">
              <p>{parent ? parent.name + ' · Parent' : student?.name || 'Dear Adeline'}</p>
              <button type="button" disabled={signingOut} onClick={signOut} onKeyDown={closeProfileOnEscape}>{signingOut ? 'Signing out…' : 'Sign out'}</button>
              {signOutError && <p role="alert">{signOutError}</p>}
            </div>
          )}
        </div>
      </header>

      <div className={styles.body}>
        <aside className={styles.sidebar}>
          <nav className={styles.menu} aria-label="Dashboard menu">
            {NAV_ITEMS.map(([icon, label, path]) => {
              const href = path === '/dashboard' ? today : path;
              return <Link key={path} href={href} className={path === '/dashboard/daily-bread' ? styles.mobileBreadLink : undefined} data-active={isActive(href)} aria-current={isActive(href) ? 'page' : undefined}>
                <b aria-hidden="true">{icon}</b><span>{label}</span>
              </Link>;
            })}
          </nav>

          <article className={styles.dailyBread}>
            <div className={styles.breadHeading}><span>DAILY BREAD</span><b aria-hidden="true">❦</b></div>
            {reading.passage ? <blockquote>“{reading.passage}”</blockquote> : <p>{dailyBread ? reading.message : 'Open today’s passage and receive the text in context.'}</p>}
            <cite>{dailyBread?.reference || 'Today’s Scripture'}{reading.passage && <> · {reading.label}</>}</cite>
            <hr />
            <p>{dailyBread?.bigIdea || 'A new family Bible lesson is ready each day.'}</p>
            <Link href="/dashboard/daily-bread" aria-current={isActive('/dashboard/daily-bread') ? 'page' : undefined} className="mt-4 inline-flex rounded-lg bg-[#2F4731] px-3 py-2 text-xs font-bold text-white">
              Start Deep Dive Study →
            </Link>
          </article>
        </aside>

        <main id="dashboard-main" tabIndex={-1} className={styles.content}>{signingOut ? <p role="status">Signing out…</p> : children}</main>
      </div>
    </div>
  );
}
