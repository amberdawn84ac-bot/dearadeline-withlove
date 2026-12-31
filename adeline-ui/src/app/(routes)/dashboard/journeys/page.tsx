'use client';
import Link from 'next/link';
import { useStudent } from '@/lib/useStudent';
import { DashboardAccess } from '@/components/nav/DashboardAccess';
import JourneyDiscovery from '@/components/classroom/JourneyDiscovery';
import { UnitShelf } from '@/components/classroom/UnitBuilder';
export default function JourneysPage() {
  const {student,parent,loading}=useStudent();
  if(loading) return <p role="status">Opening your journeys…</p>;
  if(parent) return <section className="space-y-4"><h1 className="text-3xl font-serif">Family journeys</h1><p>Explore together, create shared investigations and assign independent work to each learner.</p><Link className="underline" href="/dashboard/spaces">Open family investigations</Link></section>;
  if(!student) return <DashboardAccess/>;
  return <main className="mx-auto max-w-5xl space-y-7 text-[#183d32]">
    <h1 className="font-serif text-4xl">My learning journeys</h1>
    <JourneyDiscovery key={student.id} studentId={student.id} grade={student.gradeLevel} interests={student.interests}/>
    <UnitShelf key={student.id} student={student.id}/>
    <Link className="underline" href="/dashboard/portfolio#saved-work">See what you&apos;ve created and demonstrated →</Link>
  </main>;
}
