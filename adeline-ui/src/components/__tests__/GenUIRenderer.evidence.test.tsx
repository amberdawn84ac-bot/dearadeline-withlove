import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EvidenceFooter, PrimaryEvidenceRecords } from "@/components/GenUIRenderer";
import type { Evidence } from "@/lib/brain-client";

describe("EvidenceFooter evidence contracts", () => {
  it("renders an authored archival citation without a Witness verdict or score", () => {
    const citation: Evidence = {
      source_title: "Pacific Railway Act (1862)",
      creator_or_issuer: "United States Congress",
      date: "July 1, 1862",
      holding_institution: "U.S. National Archives",
      source_url: "https://www.archives.gov/milestone-documents/pacific-railway-act",
      item_identifier: "General Records of the United States Government",
      excerpt_or_observable_feature: "The enacted land-grant and subsidy provisions.",
      claim_supported: "Congress materially supported transcontinental railroad construction.",
    };

    render(<EvidenceFooter evidence={[citation]} />);

    expect(screen.getByRole("link", { name: "Pacific Railway Act (1862)" })).toHaveAttribute(
      "href",
      citation.source_url,
    );
    expect(screen.getByText(/United States Congress/)).toBeInTheDocument();
    expect(screen.getByText(/U\.S\. National Archives/)).toBeInTheDocument();
    expect(screen.getByText(/General Records of the United States Government/)).toBeInTheDocument();
    expect(screen.queryByText(/% match/)).not.toBeInTheDocument();
  });

  it("preserves Witness Protocol verdict and similarity rendering", () => {
    const witness: Evidence = {
      source_id: "evidence-1",
      source_title: "Verified archive passage",
      source_url: "https://example.org/source",
      witness_citation: {
        author: "Archive Author",
        year: 1901,
        archive_name: "Example Archive",
      },
      similarity_score: 0.91,
      verdict: "VERIFIED",
      chunk: "Retrieved passage",
    };

    render(<EvidenceFooter evidence={[witness]} />);

    expect(screen.getByText(/VERIFIED/)).toBeInTheDocument();
    expect(screen.getByText("91% match")).toBeInTheDocument();
  });

  it("puts the supplied record feature and claim boundary in the lesson", () => {
    const citation: Evidence = {
      source_title: "Official pesticide-use record",
      creator_or_issuer: "Community maintenance district",
      date: "2026-07-21",
      holding_institution: "Community public records portal",
      source_url: "https://example.gov/pesticide-record",
      item_identifier: "application-log-2026-07-21",
      excerpt_or_observable_feature: "The log names the product, field, date, and application rate.",
      claim_supported: "Supports when and where the recorded application occurred; it does not prove individual exposure or causation.",
    };

    render(<PrimaryEvidenceRecords evidence={[citation]} />);

    expect(screen.getByRole("link", { name: citation.source_title })).toHaveAttribute("href", citation.source_url);
    expect(screen.getByText(citation.excerpt_or_observable_feature!)).toBeInTheDocument();
    expect(screen.getByText(/it does not prove individual exposure or causation/i)).toBeInTheDocument();
  });

  it("does not crash when a block carries no evidence array at all", () => {
    // NARRATIVE/LAB_MISSION blocks legitimately omit `evidence` entirely --
    // this reproduces the production crash where the sourdough unit's first
    // block (NARRATIVE, no evidence key) threw "Cannot read properties of
    // undefined (reading 'length')" and took down the whole Space.
    expect(() => render(<EvidenceFooter evidence={undefined} />)).not.toThrow();
    expect(() => render(<PrimaryEvidenceRecords evidence={undefined} />)).not.toThrow();
  });
});

describe("Per-record citation dates", () => {
  it("does not attach the first record's date to another source", () => {
    render(<EvidenceFooter evidence={[
      { source_title: "First source", source_url: "https://example.org/first", date: "1890" },
      { source_title: "Second source", source_url: "https://example.org/second", date: "1912" },
      { source_title: "Undated source", source_url: "https://example.org/undated" },
    ]} />);
    const secondBadge = screen.getByTitle("Second source").parentElement;
    const undatedBadge = screen.getByTitle("Undated source").parentElement;
    expect(secondBadge).toHaveTextContent("1912");
    expect(secondBadge).not.toHaveTextContent("1890");
    expect(undatedBadge).not.toHaveTextContent("1890");
  });
});
