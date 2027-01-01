"use client";

import { useEffect, useState } from "react";
import { getOSRHEProgress, type OSRHEProgress, type OSRHEBucket } from "@/lib/brain-client";

const BUCKET_LABELS: Record<OSRHEBucket, string> = {
  ENGLISH_CORE: "English",
  MATH_CORE: "Mathematics",
  SCIENCE_CORE: "Science",
  SOCIAL_STUDIES: "Social studies",
  WORLD_LANGUAGE: "World language",
  PERSONAL_FINANCE: "Personal finance",
  FINE_ARTS: "Fine arts",
  ELECTIVES: "Electives",
};

export function formatRecordedCredits(value: number): string {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 15 }).format(value);
}

type View = { studentId: string; data: OSRHEProgress } | { studentId: string; error: true };

export function OSRHEDashboard({ studentId }: { studentId: string }) {
  const [view, setView] = useState<View | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!studentId) return;
    let active = true;
    getOSRHEProgress(studentId).then(data => {
      if (active) setView(data.student_id === studentId
        ? { studentId, data }
        : { studentId, error: true });
    }).catch(() => {
      if (active) setView({ studentId, error: true });
    });
    return () => { active = false; };
  }, [studentId, retry]);

  if (!studentId) return <p role="status">Select a learner to see recorded progress.</p>;

  if (!view || view.studentId !== studentId) {
    return <p role="status" className="py-10 text-center text-gray-600">Loading recorded progress…</p>;
  }

  if ("error" in view) {
    return (
      <div className="rounded-lg border border-[#E7DAC3] p-4 text-[#2F4731]">
        <p role="alert">Recorded academic progress could not be loaded.</p>
        <button type="button" className="mt-2 min-h-11 font-semibold underline" onClick={() => { setView(null); setRetry(value => value + 1); }}>
          Try again
        </button>
      </div>
    );
  }

  const data = view.data;
  const buckets = Array.from(new Set([
    ...Object.keys(BUCKET_LABELS),
    ...Object.keys(data.approved_course_credits_by_bucket),
  ]));

  return (
    <div className="space-y-6 text-[#2F4731]">
      <section className="rounded-lg border border-[#E7DAC3] bg-white p-5">
        <h3 className="text-lg font-semibold">Recorded academic progress</h3>
        <p className="mt-2 text-sm font-semibold">
          External graduation and college-admission requirements: not evaluated.
        </p>
        <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <dt className="text-sm">Sealed transcript credits (including legacy records)</dt>
            <dd className="text-2xl font-bold">{formatRecordedCredits(data.total_credits)}</dd>
          </div>
          <div>
            <dt className="text-sm">OAS mastery records rated understanding or extending</dt>
            <dd className="text-2xl font-bold">{data.oas_mastered_record_count} of {data.oas_record_count}</dd>
          </div>
        </dl>
        <p className="mt-4 text-sm">{data.scope}</p>
      </section>

      <section aria-labelledby="approved-credit-heading">
        <h3 id="approved-credit-heading" className="text-lg font-semibold">Sealed parent-approved course credits</h3>
        <p className="mt-1 text-sm">These are the recorded bucket allocations, not external required amounts.</p>
        <dl className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {buckets.map(bucket => (
            <div key={bucket} className="rounded-lg border border-[#E7DAC3] bg-white p-4">
              <dt className="text-sm font-medium">{BUCKET_LABELS[bucket as OSRHEBucket] ?? bucket}</dt>
              <dd className="mt-1 text-xl font-bold">{formatRecordedCredits(data.approved_course_credits_by_bucket[bucket] ?? 0)}</dd>
            </div>
          ))}
        </dl>
      </section>
      {data.recommendations.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {data.recommendations.map((recommendation, index) => <li key={index}>{recommendation}</li>)}
        </ul>
      )}
    </div>
  );
}
