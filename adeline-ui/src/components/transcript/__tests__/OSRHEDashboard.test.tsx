import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OSRHEDashboard } from "../OSRHEDashboard";
import { getOSRHEProgress, type OSRHEProgress } from "@/lib/brain-client";

vi.mock("@/lib/brain-client", () => ({ getOSRHEProgress: vi.fn() }));

const report = (id: string, total: number): OSRHEProgress => ({
  student_id: id,
  total_credits: total,
  osrhe_core_status: { english: null, math: null, lab_science: null, social_studies: null },
  oas_saturation: 50,
  oas_record_count: 2,
  oas_mastered_record_count: 1,
  approved_course_credits_by_bucket: { MATH_CORE: 0.125 },
  readiness_score: null,
  graduation_status: "not_evaluated",
  scope: "Recorded evidence only.",
  recommendations: [],
  last_updated: "2026-01-01T00:00:00Z",
});

describe("Recorded academic progress", () => {
  beforeEach(() => vi.resetAllMocks());

  it("shows exact sealed totals and approved bucket allocations without claiming eligibility", async () => {
    vi.mocked(getOSRHEProgress).mockResolvedValue(report("learner", 0.375));
    render(<OSRHEDashboard studentId="learner" />);
    expect(await screen.findByText("0.375")).toBeInTheDocument();
    expect(screen.getByText("0.125")).toBeInTheDocument();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    expect(screen.getByText("External graduation and college-admission requirements: not evaluated.")).toBeInTheDocument();
    expect(screen.queryByText(/23 credits|%|hours/i)).not.toBeInTheDocument();
  });

  it("cannot render another learner's result after switching", async () => {
    let finishOld!: (value: OSRHEProgress) => void;
    vi.mocked(getOSRHEProgress)
      .mockReturnValueOnce(new Promise(resolve => { finishOld = resolve; }))
      .mockResolvedValueOnce(report("sibling", 1.5));
    const { rerender } = render(<OSRHEDashboard studentId="learner" />);
    rerender(<OSRHEDashboard studentId="sibling" />);
    expect(await screen.findByText("1.5")).toBeInTheDocument();
    await act(async () => finishOld(report("learner", 0.375)));
    expect(screen.queryByText("0.375")).not.toBeInTheDocument();
    expect(screen.getByText("1.5")).toBeInTheDocument();
  });

  it("does not request an empty selection and retries a read failure honestly", async () => {
    vi.mocked(getOSRHEProgress).mockRejectedValueOnce(new Error("unavailable"))
      .mockResolvedValueOnce(report("learner", 0.375));
    const { rerender } = render(<OSRHEDashboard studentId="" />);
    expect(screen.getByText(/Select a learner/)).toBeInTheDocument();
    expect(getOSRHEProgress).not.toHaveBeenCalled();
    rerender(<OSRHEDashboard studentId="learner" />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("0.375")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("0.375")).toBeInTheDocument();
  });
});
