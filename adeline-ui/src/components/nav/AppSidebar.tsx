'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { useStudent } from '@/lib/useStudent';
import { supabase } from '@/lib/supabase';
import { clearStudentDataCaches } from '@/lib/brain-client';
import { clearAuthCookie } from '@/lib/auth-cookies';
import styles from './sites-dashboard.module.css';

const NAV_ITEMS = [
  ['☀', 'Today', '/dashboard'],
  ['▥', 'Explore', '/dashboard/explore'],
  ['☕', 'Family Room', '/dashboard/family'],
  ['⚒', 'Project Workshop', '/dashboard/projects'],
  ['▧', 'Portfolio', '/dashboard/portfolio'],
  ['▤', 'Reading Nook', '/dashboard/reading-nook'],
  ['☆', 'Opportunities', '/dashboard/opportunities'],
  ['⚙', 'Settings', '/dashboard/settings'],
] as const;

export function AppSidebar({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { student, parent } = useStudent();
  const today = parent ? '/dashboard/parent' : '/dashboard';
  const [profileOpen, setProfileOpen] = useState(false);
  const [dailyBread, setDailyBread] = useState<{ verse: string; reference: string; bigIdea: string; practice: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    void fetch(`/brain/daily-bread?day=${new Date().toLocaleDateString('en-CA')}`, { cache: 'no-store' })
      .then((response) => response.ok ? response.json() : null)
      .then((data) => { if (!cancelled && data?.verse) setDailyBread(data); })
      .catch(() => undefined);
    return () => { cancelled = true; };
  }, []);

  const initial = ((parent?.name || student?.name)?.trim()?.[0] || 'A').toUpperCase();

  const isActive = (href: string) => {
    const clean = href.split('#')[0];
    if (clean === today) return pathname === '/dashboard' || pathname === today;
    if (clean === '/dashboard/explore' && pathname === '/dashboard/spaces') return true;
    return pathname === clean || pathname.startsWith(`${clean}/`);
  };

  async function signOut() {
    clearStudentDataCaches();
    await Promise.allSettled([
      fetch('/api/student-auth', { method: 'DELETE' }),
      clearAuthCookie(),
      supabase.auth.signOut(),
    ]);
    router.replace('/login');
    router.refresh();
  }

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <Link href={today} className={styles.brand}>Dear Adeline</Link>
        <div className={styles.profileWrap}>
          <button
            type="button"
            className={styles.profileButton}
            onClick={() => setProfileOpen((open) => !open)}
            aria-label={parent ? 'Parent profile' : student ? 'Student profile' : 'Account'}
            aria-expanded={profileOpen}
          >
            {initial}
          </button>
          {profileOpen && (
            <div className={styles.profileMenu}>
              <p>{parent ? parent.name + ' · Parent' : student?.name || 'Dear Adeline'}</p>
              <button type="button" onClick={signOut}>Sign out</button>
            </div>
          )}
        </div>
      </header>

      <div className={styles.body}>
        <aside className={styles.sidebar} aria-label="Dashboard menu">
          <nav className={styles.menu}>
            {NAV_ITEMS.map(([icon, label, path]) => {
              const href = path === '/dashboard' ? today : path;
              return <Link key={path} href={href} data-active={isActive(href)} aria-current={isActive(href) ? 'page' : undefined}>
                <b aria-hidden="true">{icon}</b><span>{label}</span>
              </Link>;
            })}
          </nav>

          <article className={styles.dailyBread}>
            <div className={styles.breadHeading}><span>DAILY BREAD</span><b>❦</b></div>
            <blockquote>“{dailyBread?.verse || 'Open today’s passage and receive the text in context.'}”</blockquote>
            <cite>{dailyBread?.reference || 'Today’s Scripture'}</cite>
            <hr />
            <p>{dailyBread?.bigIdea || 'A new family Bible lesson is ready each day.'}</p>
            <Link href="/dashboard/daily-bread" className="mt-4 inline-flex rounded-lg bg-[#2F4731] px-3 py-2 text-xs font-bold text-white">
              Start Deep Dive Study →
            </Link>
          </article>
        </aside>

        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
}
