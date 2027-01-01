"use client";

import { useState, useEffect, useCallback } from "react";
import { Download, Loader2, BookOpen, Hammer, Zap } from "lucide-react";
import {
  downloadMasteryPortfolio,
  fetchStudentState,
  getLessonPortfolio,
  getOSRHEProgress,
  listActivities,
} from "@/lib/brain-client";
import type { ActivityEntry, LessonPortfolioItem } from "@/lib/brain-client";
import SavedClassroomWork from "@/components/classroom/SavedClassroomWork";
import { formatRecordedCredits } from "@/components/transcript/OSRHEDashboard";
import Link from 'next/link';
import { useStudent } from "@/lib/useStudent";

const TRACK_LABELS: Record<string, string> = {
  CREATION_SCIENCE: "Creation Science",
  HEALTH_NATUROPATHY: "Health & Naturopathy",
  HOMESTEADING: "Homesteading",
  GOVERNMENT_ECONOMICS: "Government & Economics",
  JUSTICE_CHANGEMAKING: "Justice & Changemaking",
  DISCIPLESHIP: "Discipleship",
  TRUTH_HISTORY: "Truth & History",
  ENGLISH_LITERATURE: "English & Literature",
  APPLIED_MATHEMATICS: "Applied Mathematics",
  CREATIVE_ECONOMY: "Creative Economy",
};

const TRACK_COLOR: Record<string, string> = {
  CREATION_SCIENCE: "#166534",
  HEALTH_NATUROPATHY: "#9A3F4A",
  HOMESTEADING: "#166534",
  GOVERNMENT_ECONOMICS: "#2F4731",
  JUSTICE_CHANGEMAKING: "#9A3F4A",
  DISCIPLESHIP: "#BD6809",
  TRUTH_HISTORY: "#2F4731",
  ENGLISH_LITERATURE: "#BD6809",
  APPLIED_MATHEMATICS: "#2F4731",
  CREATIVE_ECONOMY: "#BD6809",
};

export default function PortfolioPage() {
  const { student, parent } = useStudent();
  if (parent) return <div className="space-y-3 p-6"><h1 className="text-2xl font-bold">Family portfolios</h1><p>Choose a learner in your family dashboard to review their authorized work and download their learning portfolio.</p><Link href="/dashboard/parent#family-learners" className="inline-flex min-h-11 items-center font-semibold underline">Choose a learner</Link></div>;
  const studentId = student?.id ?? '';
  if (!studentId) return <p role="status" className="p-6">Select a learner to view the portfolio.</p>;
  return <PortfolioContent key={studentId} studentId={studentId} />;
}

function PortfolioContent({ studentId }: { studentId: string }) {
  const [activities, setActivities] = useState<ActivityEntry[]>([]);
  const [investigations, setInvestigations] = useState<LessonPortfolioItem[]>([]);
  const [totalCredits, setTotalCredits] = useState<number | null>(null);
  const [trackCount, setTrackCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPortfolio = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [actData, lessonData, stateData, creditData] = await Promise.allSettled([
        listActivities(studentId),
        getLessonPortfolio(studentId),
        fetchStudentState(studentId),
        getOSRHEProgress(studentId),
      ]);

      if (actData.status === "fulfilled") {
        setActivities(actData.value.activities);
      }

      if (lessonData.status === "fulfilled") {
        setInvestigations(lessonData.value);
      }

      if (stateData.status === "fulfilled") {
        const activeTracks = Object.values(stateData.value.tracks).filter(
          (t) => t.lesson_count > 0,
        ).length;
        setTrackCount(activeTracks);
      }
      setTotalCredits(creditData.status === "fulfilled" && creditData.value.student_id === studentId
        ? creditData.value.total_credits : null);
      if ([actData, lessonData, stateData, creditData].some(result => result.status === "rejected") ||
          (creditData.status === "fulfilled" && creditData.value.student_id !== studentId)) {
        setError("Some portfolio records could not be loaded. Try again.");
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load portfolio.");
    } finally {
      setLoading(false);
    }
  }, [studentId]);

  useEffect(() => {
    if (studentId) loadPortfolio();
  }, [loadPortfolio]);

  const handleDownload = async () => {
    setDownloading(true);
    try {
      if (!studentId) return;
      const blob = await downloadMasteryPortfolio(studentId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `adeline-portfolio-${studentId}.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (e: unknown) {
      setError(
        e instanceof Error ? e.message : "Failed to download portfolio.",
      );
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FFFEF7] pb-12">
      <div className="max-w-4xl mx-auto">
        {/* Header */}
        <div className="px-6 py-8 border-b border-[#E7DAC3] flex items-start justify-between">
          <div>
            <h1
              className="text-4xl font-bold text-[#2F4731]"
              style={{ fontFamily: "var(--font-emilys-candy), cursive" }}
            >
              My Portfolio
            </h1>
            <p className="text-sm text-[#2F4731]/60 mt-2">
              Your saved work, projects, activities, and learning records.
            </p>
          </div>
          <button
            onClick={handleDownload}
            disabled={downloading}
            className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold text-white transition-all hover:brightness-110 disabled:opacity-50"
            style={{ background: "#2F4731" }}
          >
            {downloading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Download className="w-4 h-4" />
            )}
            Download PDF
          </button>
        </div>

        {/* Stats */}
        <div className="px-6 py-6 grid grid-cols-3 gap-4">
          <div className="rounded-2xl border border-[#E7DAC3] bg-white p-4">
            <p className="text-xs font-bold uppercase tracking-widest text-[#2F4731]/50 mb-1">
              Activity and project records shown
            </p>
            <p className="text-3xl font-bold text-[#2F4731]">
              {activities.length + investigations.length}
            </p>
          </div>
          <div className="rounded-2xl border border-[#E7DAC3] bg-white p-4">
            <p className="text-xs font-bold uppercase tracking-widest text-[#BD6809]/70 mb-1">
              Sealed transcript credits
            </p>
            <p className="text-3xl font-bold text-[#BD6809]">
              {totalCredits === null ? "—" : formatRecordedCredits(totalCredits)}
            </p>
          </div>
          <div className="rounded-2xl border border-[#E7DAC3] bg-white p-4">
            <p className="text-xs font-bold uppercase tracking-widest text-[#9A3F4A]/70 mb-1">
              Active Tracks
            </p>
            <p className="text-3xl font-bold text-[#9A3F4A]">{trackCount}</p>
          </div>
        </div>

        {studentId && <div className="px-6 pb-6"><SavedClassroomWork key={studentId} studentId={studentId} /></div>}

        {/* Content */}
        <div className="px-6">
          {loading && (
            <div className="flex items-center justify-center py-16 gap-3">
              <Loader2 className="w-6 h-6 animate-spin text-[#BD6809]" />
              <p className="text-[#2F4731]/60 italic">
                Loading your portfolio...
              </p>
            </div>
          )}

          {error && (
            <div className="rounded-2xl border-2 border-[#9A3F4A]/30 bg-[#FEF2F2] p-6 text-center mb-6">
              <p className="text-sm font-bold text-[#9A3F4A]">{error}</p>
              <button
                onClick={loadPortfolio}
                className="mt-3 text-xs font-bold text-[#9A3F4A] underline"
              >
                Try again
              </button>
            </div>
          )}

          {!loading && activities.length === 0 && investigations.length === 0 && !error && (
            <div className="text-center py-16 space-y-4">
              <p className="text-5xl">🌱</p>
              <h2
                className="text-2xl font-bold text-[#2F4731]"
                style={{ fontFamily: "var(--font-emilys-candy), cursive" }}
              >
                Your portfolio is waiting
              </h2>
              <p className="text-sm text-[#2F4731]/60 max-w-md mx-auto">
                Complete projects, finish books, and report real-world activities
                to build your record of learning. Credit is tracked separately through
                reviewed evidence and parent-approved course awards.
              </p>
            </div>
          )}

          {!loading && (activities.length > 0 || investigations.length > 0) && (
            <div className="space-y-3">
              {investigations.map((item) => {
                const color = TRACK_COLOR[item.track] ?? "#2F4731";
                return (
                  <div key={item.lesson_id} className="rounded-2xl border border-[#E7DAC3] bg-white p-5 flex items-start gap-4">
                    <div className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 text-white" style={{ background: color }}>
                      <Hammer className="w-5 h-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <h3 className="font-bold text-[#2F4731] text-sm">{item.title}</h3>
                      {item.artifact_description && <p className="mt-1 text-xs text-[#2F4731]/70">{item.artifact_description}</p>}
                      {item.reflection && (item.evidence_only
                        ? <details className="mt-2 text-sm text-[#2F4731]">
                            <summary className="cursor-pointer font-semibold">Read saved work</summary>
                            <p className="mt-2 whitespace-pre-wrap break-words">{item.reflection}</p>
                          </details>
                        : <p className="mt-2 line-clamp-3 text-xs italic text-[#2F4731]/55">“{item.reflection}”</p>)}
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <span className="text-[9px] font-black uppercase tracking-widest px-1.5 py-0.5 rounded-full text-white" style={{ background: color }}>
                          {TRACK_LABELS[item.track] ?? item.track}
                        </span>
                        {item.sealed_at && <span className="text-[10px] text-[#2F4731]/40">{new Date(item.sealed_at).toLocaleDateString()}</span>}
                      </div>
                    </div>
                  </div>
                );
              })}
              {activities.map((act) => {
                const color =
                  TRACK_COLOR[act.primary_track] ?? "#2F4731";
                const label =
                  TRACK_LABELS[act.primary_track] ?? act.primary_track;

                return (
                  <div
                    key={act.activity_id}
                    className="rounded-2xl border border-[#E7DAC3] bg-white p-5 flex items-start gap-4"
                  >
                    <div
                      className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 text-white"
                      style={{ background: color }}
                    >
                      {act.credit_type === "CREATIVE" ? (
                        <Hammer className="w-5 h-5" />
                      ) : act.credit_type === "HOMESTEAD" ? (
                        <Zap className="w-5 h-5" />
                      ) : (
                        <BookOpen className="w-5 h-5" />
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <h3 className="font-bold text-[#2F4731] text-sm">
                        {act.course_title}
                      </h3>
                      <p className="text-xs text-[#2F4731]/60 mt-0.5 line-clamp-2">
                        {act.activity_description}
                      </p>
                      <div className="flex items-center gap-2 mt-2 flex-wrap">
                        <span
                          className="text-[9px] font-black uppercase tracking-widest px-1.5 py-0.5 rounded-full text-white"
                          style={{ background: color }}
                        >
                          {label}
                        </span>
                        <span className="text-[10px] text-[#2F4731]/40">
                          {act.evidence_saved ? "Saved for review · credit separate" : act.sealed_at ? `${formatRecordedCredits(act.credit_hours)} historical recorded credits` : "Unsealed activity record"}
                        </span>
                        <span className="text-[10px] text-[#2F4731]/40">
                          {new Date(act.sealed_at || act.activity_date).toLocaleDateString()}
                        </span>
                      </div>
                      {act.evidence_urls?.length > 0 && (
                        <div className="mt-3 flex gap-2 overflow-x-auto">
                          {act.evidence_urls.map((url) => (
                            <img key={url} src={url} alt={`Evidence for ${act.course_title}`} className="h-24 w-24 rounded-xl border border-[#E7DAC3] object-cover" />
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}


