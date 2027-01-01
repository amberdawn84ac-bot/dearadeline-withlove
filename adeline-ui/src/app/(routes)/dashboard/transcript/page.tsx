"use client";

import { useState } from "react";
import Link from "next/link";
import { OSRHEDashboard } from "@/components/transcript/OSRHEDashboard";
import { downloadOfficialTranscript, downloadMasteryPortfolio } from "@/lib/brain-client";
import { Download } from "lucide-react";
import { useStudent } from "@/lib/useStudent";

type TabType = "osrhe" | "official" | "portfolio";

export default function TranscriptPage() {
  const { student, parent } = useStudent();
  const studentId = student?.id ?? '';
  const [activeTab, setActiveTab] = useState<TabType>("osrhe");
  const [downloadingOfficial, setDownloadingOfficial] = useState(false);
  const [downloadingPortfolio, setDownloadingPortfolio] = useState(false);

  const handleDownloadOfficial = async () => {
    try {
      setDownloadingOfficial(true);
      if (!studentId) return;
      const blob = await downloadOfficialTranscript(studentId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `official-transcript-${studentId}.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (error) {
      console.error("Failed to download official transcript:", error);
      alert("Failed to download official transcript. Please try again.");
    } finally {
      setDownloadingOfficial(false);
    }
  };

  const handleDownloadPortfolio = async () => {
    try {
      setDownloadingPortfolio(true);
      if (!studentId) return;
      const blob = await downloadMasteryPortfolio(studentId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `mastery-portfolio-${studentId}.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (error) {
      console.error("Failed to download mastery portfolio:", error);
      alert("Failed to download mastery portfolio. Please try again.");
    } finally {
      setDownloadingPortfolio(false);
    }
  };

  if (parent) return <div className="space-y-3 p-6"><h1 className="text-2xl font-bold">Family academic records</h1><p>Choose a learner in your family dashboard to review recorded academic progress and download their official transcript or learning portfolio.</p><Link href="/dashboard/parent#family-learners" className="inline-flex min-h-11 items-center font-semibold underline">Choose a learner</Link></div>;
  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900">Academic Transcript</h1>
          <p className="text-gray-600 mt-2">
            View your recorded academic progress, official transcript, and learning portfolio
          </p>
        </div>

        {/* Tabs */}
        <div className="bg-white border-b border-gray-200 mb-6">
          <div className="flex gap-8">
            <button
              onClick={() => setActiveTab("osrhe")}
              className={`px-4 py-4 text-sm font-medium border-b-2 transition-colors ${
                activeTab === "osrhe"
                  ? "border-blue-600 text-blue-600"
                  : "border-transparent text-gray-600 hover:text-gray-900"
              }`}
            >
              Recorded Progress
            </button>
            <button
              onClick={() => setActiveTab("official")}
              className={`px-4 py-4 text-sm font-medium border-b-2 transition-colors ${
                activeTab === "official"
                  ? "border-blue-600 text-blue-600"
                  : "border-transparent text-gray-600 hover:text-gray-900"
              }`}
            >
              Official Transcript
            </button>
            <button
              onClick={() => setActiveTab("portfolio")}
              className={`px-4 py-4 text-sm font-medium border-b-2 transition-colors ${
                activeTab === "portfolio"
                  ? "border-blue-600 text-blue-600"
                  : "border-transparent text-gray-600 hover:text-gray-900"
              }`}
            >
              Learning Portfolio
            </button>
          </div>
        </div>

        {/* Tab Content */}
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          {activeTab === "osrhe" && (
            <div>
              <OSRHEDashboard studentId={studentId} />
            </div>
          )}

          {activeTab === "official" && (
            <div className="space-y-4">
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                <p className="text-blue-900 text-sm">
                  Your recorded, parent-approved courses and grades, where recorded. External graduation and admission eligibility are not certified.
                </p>
              </div>
              <button
                onClick={handleDownloadOfficial}
                disabled={downloadingOfficial || !studentId}
                className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 transition-colors"
              >
                <Download className="w-4 h-4" />
                {downloadingOfficial ? "Downloading..." : "Download Official Transcript"}
              </button>
            </div>
          )}

          {activeTab === "portfolio" && (
            <div className="space-y-4">
              <div className="bg-purple-50 border border-purple-200 rounded-lg p-4">
                <p className="text-purple-900 text-sm">
                  Saved work, projects, activities, and reading records. These records do not automatically establish mastery or academic credit.
                </p>
              </div>
              <button
                onClick={handleDownloadPortfolio}
                disabled={downloadingPortfolio || !studentId}
                className="flex items-center gap-2 px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:bg-gray-400 transition-colors"
              >
                <Download className="w-4 h-4" />
                {downloadingPortfolio ? "Downloading..." : "Download Learning Portfolio"}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}


