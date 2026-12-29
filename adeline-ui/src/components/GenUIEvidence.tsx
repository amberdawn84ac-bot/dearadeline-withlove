import { clsx } from "clsx";
import type { Evidence } from "@/lib/brain-client";
import { SourceBadge } from "./SourceBadge";
import css from "./GenUIRenderer.module.css";

export interface ExtendedEvidence extends Evidence {
  source_type?: "PRIMARY_SOURCE" | "DECLASSIFIED_GOV" | "ARCHIVE_ORG" | "ACADEMIC_JOURNAL" | "PERSONAL_COLLECTION";
}

// ── Witness verdict badge ─────────────────────────────────────────────────────

type WitnessVerdict = NonNullable<Evidence["verdict"]>;

function VerdictBadge({ verdict }: { verdict: WitnessVerdict }) {
  const icons: Record<WitnessVerdict, string> = {
    VERIFIED:         "✓",
    ARCHIVE_SILENT:   "◎",
    RESEARCH_MISSION: "?",
  };
  const badgeClass =
    verdict === "VERIFIED"         ? css.verdictVerified :
    verdict === "ARCHIVE_SILENT"   ? css.verdictArchiveSilent :
    css.verdictResearchMission;
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase tracking-wider",
        badgeClass
      )}
    >
      {icons[verdict]} {verdict.replace(/_/g, " ")}
    </span>
  );
}

/** Each source gets its own citation date; never borrow another source's year. */
function citationYear(evidence: Evidence): number | undefined {
  const date = evidence.witness_citation?.year ?? evidence.date;
  return typeof date === "number"
    ? date
    : Number(String(date ?? "").match(/\b\d{4}\b/)?.[0]) || undefined;
}

// ── Evidence footer ───────────────────────────────────────────────────────────

export function EvidenceFooter({ evidence }: { evidence: Evidence[] | undefined }) {
  if (!evidence?.length) return null;
  const ev = evidence[0];
  const creator = ev.witness_citation?.author || ev.creator_or_issuer;
  const citationDate = ev.witness_citation?.year ?? ev.date;
  return (
    <div className="mt-3 pt-3 border-t border-[#E7DAC3] space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {ev.verdict && <VerdictBadge verdict={ev.verdict} />}
        <span className="text-[11px] text-[#2F4731]/60 truncate max-w-xs">
          {ev.source_url ? (
            <a
              href={ev.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="underline hover:text-[#BD6809] transition-colors"
            >
              {ev.source_title}
            </a>
          ) : (
            ev.source_title
          )}
          {creator && ` · ${creator}`}
          {citationDate && ` (${citationDate})`}
          {ev.holding_institution && ` · ${ev.holding_institution}`}
        </span>
        {typeof ev.similarity_score === "number" && <span className="text-[10px] text-[#2F4731]/40 ml-auto shrink-0">
          {(ev.similarity_score * 100).toFixed(0)}% match
        </span>}
        {typeof ev.similarity_score !== "number" && ev.item_identifier && <span className="text-[10px] text-[#2F4731]/40 ml-auto shrink-0">
          {ev.item_identifier}
        </span>}
      </div>
      {evidence.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {evidence.map((ev, i) => (
            <SourceBadge
              key={ev.source_id || i}
              sourceType={(ev as ExtendedEvidence).source_type ?? "PRIMARY_SOURCE"}
              sourceTitle={ev.source_title}
              sourceUrl={ev.source_url}
              citationYear={citationYear(ev)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function PrimaryEvidenceRecords({ evidence }: { evidence: Evidence[] | undefined }) {
  const records = (evidence ?? []).filter((item) =>
    Boolean(
      item.source_title &&
      item.source_url &&
      item.holding_institution &&
      item.item_identifier &&
      item.excerpt_or_observable_feature &&
      item.claim_supported
    )
  );
  if (!records.length) return <EvidenceFooter evidence={evidence} />;
  return (
    <div className="mt-5 grid gap-4" aria-label="Supplied primary records">
      {records.map((record, index) => {
        const creator = record.creator_or_issuer || record.witness_citation?.author;
        const date = record.date ?? record.witness_citation?.year;
        return (
          <article key={`${record.source_url}-${record.item_identifier}`} className="rounded-xl border border-[#CDBFA8] bg-[#FFFDF7] p-5">
            <p className="text-[10px] font-black uppercase tracking-[.16em] text-[#9A3F4A]">Record {index + 1}</p>
            <h3 className="mt-2 text-lg font-bold leading-6 text-[#2F4731]">
              <a href={record.source_url} target="_blank" rel="noopener noreferrer" className="underline decoration-[#BD6809]/45 underline-offset-4 hover:text-[#9A3F4A]">
                {record.source_title}
              </a>
            </h3>
            <p className="mt-2 text-xs leading-5 text-[#2F4731]/65">
              {[creator, date, record.holding_institution, record.item_identifier].filter(Boolean).join(" · ")}
            </p>
            <blockquote className="mt-4 border-l-4 border-[#BD6809] pl-4 font-body text-[16px] leading-7 text-[#2F4731]">
              {record.excerpt_or_observable_feature}
            </blockquote>
            <p className="mt-4 font-body text-sm leading-6 text-[#2F4731]/75"><b>What this record can support:</b> {record.claim_supported}</p>
          </article>
        );
      })}
    </div>
  );
}

