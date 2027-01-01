"use client";

import CourseScopeForm from "@/components/parent/CourseScopeForm";
import { useEffect, useState } from "react";
import { getCreditDashboard, approveCourseProposal, listAvailableProfiles } from "@/lib/brain-client";
import type { CreditDashboard, OklahomaProfile } from "@/lib/brain-client";

interface Props {
  studentId: string;
}

export function CreditDashboardComponent({ studentId }: Props) {
  const [dashboard, setDashboard] = useState<CreditDashboard | null>(null);
  const [profiles, setProfiles] = useState<OklahomaProfile[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [approvingProposalId, setApprovingProposalId] = useState<string | null>(null);

  useEffect(() => {
    async function loadData() {
      try {
        setIsLoading(true);
        const [dashboardData, profilesData] = await Promise.all([
          getCreditDashboard(studentId),
          listAvailableProfiles(),
        ]);
        setDashboard(dashboardData);
        setProfiles(profilesData);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load credit data");
      } finally {
        setIsLoading(false);
      }
    }

    void loadData();
    const refresh = (event: Event) => { if ((event as CustomEvent<string>).detail === studentId) void loadData(); };
    window.addEventListener('adeline-evidence-reviewed', refresh);
    return () => window.removeEventListener('adeline-evidence-reviewed', refresh);
  }, [studentId]);

  const handleApproveProposal = async (proposalId: string) => {
    try {
      setApprovingProposalId(proposalId);
      await approveCourseProposal(studentId, proposalId);
      const updated = await getCreditDashboard(studentId);
      setDashboard(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve proposal");
    } finally {
      setApprovingProposalId(null);
    }
  };

  if (isLoading) return <div className="p-6 text-center">Loading credit data...</div>;
  if (error) return <div className="p-6 text-red-600">Error: {error}</div>;
  if (!dashboard) return <div className="p-6">No credit data available.</div>;

  const currentProfile = profiles.find((p) => p.key === dashboard.currentProfile);

  return (
    <div className="space-y-6 p-6">
      {/* Header section with portfolio info */}
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="text-2xl font-bold text-gray-900">Academic Portfolio</h2>
        <p className="mt-2 text-sm text-gray-600">
          Progress comes from reviewed demonstrations against a defined course scope. Course credits require parent approval. The planning profile does not certify external graduation eligibility or compliance.
        </p>
        {currentProfile && (
          <div className="mt-4 flex items-center gap-2">
            <span className="text-sm font-medium text-gray-700">Selected planning profile:</span>
            <span className="rounded-full bg-blue-100 px-3 py-1 text-sm text-blue-900">{currentProfile.name}</span>
          </div>
        )}
      </div>

      <CourseScopeForm studentId={studentId} onSaved={() => { void getCreditDashboard(studentId).then(setDashboard).catch(() => setError('Could not refresh course progress.')); }} />
      {/* Credit Buckets section with progress bars */}
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h3 className="text-lg font-semibold text-gray-900">Mastery Evidence by Bucket</h3>
        <div className="mt-4 space-y-4">
          {dashboard.buckets.map((bucket) => {
            return (
              <div key={bucket.bucket} className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-gray-900">{bucket.bucket}</span>
                  <span className="text-sm text-gray-600">
                    {bucket.creditEarned ?? 0} approved credits
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium">{bucket.masteryGrade}</span>
                  <span className="text-xs text-gray-600">({bucket.evidenceCount} pieces of evidence)</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Pending Proposals section with approve button */}
      {dashboard.pendingProposals.length > 0 && (
        <div className="rounded-lg border border-gray-200 bg-white p-6">
          <h3 className="text-lg font-semibold text-gray-900">Pending Course Proposals</h3>
          <div className="mt-4 space-y-3">
            {dashboard.pendingProposals.map((proposal) => (
              <div key={proposal.proposalId} className="flex flex-col gap-4 rounded-lg border border-yellow-200 bg-yellow-50 p-4">
                <div>
                  <p className="font-medium text-gray-900">{proposal.externalCourseName}</p>
                  <p className="text-sm text-gray-600">{proposal.bucket}</p>
                  <details className="mt-2 text-sm"><summary className="cursor-pointer">Review course scope</summary><p className="mt-2">{proposal.rationale}</p><ul className="mt-2 list-disc pl-5">{proposal.targets?.map(t => <li key={t.id}>{t.title}</li>)}</ul></details>
                  <p className="mt-1 text-xs text-gray-500">{proposal.masteryPercentage}% of course targets demonstrated · {proposal.creditUnits ?? 0} proposed credits</p>
                </div>
                {proposal.ready === false && <p className="text-sm">{proposal.missingSkills?.length ?? 0} objectives still need evidence. At least two independent lessons are required.{Boolean(proposal.conflictingSkills?.length) && ' Some targets are already credited elsewhere.'}</p>}
                <button
                  onClick={() => handleApproveProposal(proposal.proposalId)}
                  disabled={approvingProposalId === proposal.proposalId || proposal.ready === false}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {approvingProposalId === proposal.proposalId ? "Approving..." : "Approve"}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Approved Courses section */}
      {dashboard.approvedCourses.length > 0 && (
        <div className="rounded-lg border border-gray-200 bg-white p-6">
          <h3 className="text-lg font-semibold text-gray-900">Parent-approved transcript</h3>
          <div className="mt-4 space-y-3">
            {dashboard.approvedCourses.map((course) => (
              <div key={course.proposalId} className="flex flex-col gap-4 rounded-lg border border-green-200 bg-green-50 p-4">
                <div>
                  <p className="font-medium text-gray-900">{course.externalCourseName}</p>
                  <p className="text-sm text-gray-600">{course.bucket}</p>
                </div>
                <div className="text-right">
                  <p className="font-semibold text-green-900">{course.creditUnits ?? 0} course credits</p>
                  <p className="text-xs text-gray-500">Grade: {course.masteryGrade}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {dashboard.pendingProposals.length === 0 && dashboard.approvedCourses.length === 0 && (
        <div className="rounded-lg border border-gray-200 bg-gray-50 p-6 text-center">
          <p className="text-gray-600">No courses yet. Reviewed mastery evidence will support course proposals.</p>
        </div>
      )}
    </div>
  );
}

