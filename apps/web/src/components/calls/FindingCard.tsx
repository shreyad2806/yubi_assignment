"use client";

import { AlertOctagon, Cpu, FileSearch } from "lucide-react";
import type { Finding } from "@/lib/types";
import { OutcomeBadge, Pill, SeverityBadge } from "@/components/ui/badges";
import { POLICY_BY_ID } from "@/lib/mock-data/policies";
import { evidenceSegmentIds } from "@/lib/evidence";
import { cn, formatClock } from "@/lib/utils";
import type { TranscriptSegment } from "@/lib/types";

interface Props {
  finding: Finding;
  selected: boolean;
  segments: TranscriptSegment[];
  onSelect: () => void;
}

export function FindingCard({ finding: f, selected, segments, onSelect }: Props) {
  const policy = POLICY_BY_ID[f.policyId];
  const refs = evidenceSegmentIds(f);
  return (
    <article
      data-finding-id={f.id}
      data-selected={selected ? "true" : "false"}
      className={cn("rounded-lg border bg-surface transition-shadow", selected ? "border-accent shadow-[0_0_0_3px_rgba(91,69,224,0.15)]" : "border-line hover:border-line-strong")}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        aria-label={`${policy.name}: ${f.outcome.replace("_", " ")}. Highlight evidence in transcript.`}
        className="block w-full rounded-t-lg p-3 text-left"
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <OutcomeBadge outcome={f.outcome} />
          <SeverityBadge severity={f.severity} />
        </div>
        <h3 className="mt-2 text-sm font-semibold text-ink">{policy.name}</h3>
        <p className="mt-0.5 font-mono text-[11px] text-ink-3">
          {f.policyId} · {f.policyVersion}
        </p>
      </button>
      <div className="space-y-2.5 border-t border-line px-3 pb-3 pt-2.5 text-[13px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <Pill tone={f.evaluator === "deterministic" ? "accent" : "neutral"}>
            <Cpu className="size-3" aria-hidden />
            {f.evaluator === "deterministic" ? "Deterministic" : "Semantic"}
          </Pill>
          {f.evaluator === "deterministic" ? (
            <span className="text-xs text-ink-3">Rule {f.ruleId} · exact match, no confidence score</span>
          ) : f.confidence !== null ? (
            <span className="text-xs text-ink-3" title="Raw model-reported score. It has not been calibrated against labelled outcomes and is not a probability.">
              Model confidence <span className="tnum font-medium text-ink-2">{f.confidence.toFixed(2)}</span> · uncalibrated
            </span>
          ) : (
            <span className="text-xs text-ink-3">No confidence (evaluation incomplete)</span>
          )}
        </div>
        <p className="leading-snug text-ink-2">{f.rationale}</p>
        {f.errorDetail ? (
          <p className="flex items-start gap-1.5 rounded-md border border-line-strong bg-grey-soft px-2 py-1.5 text-xs text-ink-2">
            <AlertOctagon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            {f.errorDetail}
          </p>
        ) : null}
        {refs.length > 0 ? (
          <div>
            <p className="mb-1 flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-ink-3">
              <FileSearch className="size-3" aria-hidden /> Evidence
            </p>
            <ul className="flex flex-wrap gap-1.5">
              {refs.map((id) => {
                const seg = segments.find((s) => s.id === id);
                return (
                  <li key={id}>
                    <button type="button" onClick={onSelect} className="rounded border border-line bg-canvas px-1.5 py-0.5 font-mono text-[11px] text-ink-2 hover:border-accent hover:text-accent-strong">
                      {id.split("_").slice(-1)[0]}
                      {seg ? ` · ${formatClock(seg.startSec)}` : ""}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : f.outcome === "evaluation_error" ? null : (
          <p className="text-xs text-ink-3">No transcript evidence attached.</p>
        )}
      </div>
    </article>
  );
}
