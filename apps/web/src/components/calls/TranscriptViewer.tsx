"use client";

import * as React from "react";
import type { Finding, Severity, TranscriptSegment } from "@/lib/types";
import { buildPieces, findingsForSegment } from "@/lib/evidence";
import { cn, formatClock } from "@/lib/utils";
import { Bot, User } from "lucide-react";

const SEV_RING: Record<Severity, string> = {
  critical: "border-l-crit bg-crit-soft/50",
  high: "border-l-high bg-high-soft/60",
  medium: "border-l-warn bg-warn-soft/60",
  low: "border-l-line-strong bg-subtle",
};

export function EvidenceHighlight({ children, selected, role, onClick }: { children: React.ReactNode; selected: boolean; role: "trigger" | "context"; onClick?: () => void }) {
  return (
    <mark
      data-evidence={role}
      data-selected={selected ? "true" : "false"}
      onClick={onClick}
      className={cn(
        "rounded-[3px] px-0.5 text-ink",
        selected
          ? role === "trigger"
            ? "bg-[#ffe27a] underline decoration-crit decoration-2 underline-offset-2 shadow-[0_0_0_2px_#ffe27a]"
            : "bg-[#fff0b8] shadow-[0_0_0_2px_#fff0b8]"
          : role === "trigger"
            ? "bg-crit/10 underline decoration-crit/60 decoration-dotted underline-offset-2"
            : "bg-ink/5",
      )}
    >
      {children}
    </mark>
  );
}

interface Props {
  segments: TranscriptSegment[];
  findings: Finding[];
  selectedFindingId: string | null;
  onSelectFinding: (id: string) => void;
  /** Increments each time a selection should re-trigger the flash animation. */
  flashToken: number;
  agentLabel: string;
}

export function TranscriptViewer({ segments, findings, selectedFindingId, onSelectFinding, flashToken, agentLabel }: Props) {
  const selected = findings.find((f) => f.id === selectedFindingId) ?? null;
  const selectedSegments = new Set(selected?.evidence.map((e) => e.segmentId) ?? []);
  const refs = React.useRef<Record<string, HTMLLIElement | null>>({});

  // Scroll to the first segment of the selected finding (trigger spans first).
  React.useEffect(() => {
    if (!selected) return;
    const ordered = [...selected.evidence].sort((a, b) => (a.role === b.role ? 0 : a.role === "trigger" ? -1 : 1));
    const first = ordered[0];
    if (!first) return;
    const el = refs.current[first.segmentId];
    el?.scrollIntoView({ block: "center", behavior: window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [selected, flashToken]);

  return (
    <ol className="space-y-2" aria-label="Call transcript">
      {segments.map((seg) => {
        const segFindings = findingsForSegment(findings, seg.id);
        const isSelected = selectedSegments.has(seg.id);
        const pieces = buildPieces(seg.text, findings, seg.id);
        const worst = segFindings[0] ? segFindings.reduce((a, b) => (rank(b.severity) > rank(a.severity) ? b : a)) : null;
        const interactive = segFindings.length > 0;
        return (
          <li
            key={seg.id}
            id={seg.id}
            ref={(el) => {
              refs.current[seg.id] = el;
            }}
            data-segment-id={seg.id}
            data-highlighted={isSelected ? "true" : "false"}
            data-flagged={interactive ? "true" : "false"}
            className="scroll-mt-24"
          >
            <div
              key={isSelected ? `flash-${flashToken}` : "idle"}
              role={interactive ? "button" : undefined}
              tabIndex={interactive ? 0 : undefined}
              aria-pressed={interactive ? isSelected : undefined}
              aria-label={interactive ? `Segment ${seg.seq}, ${seg.speaker}, linked to ${segFindings.length} finding${segFindings.length > 1 ? "s" : ""}. Select to view finding.` : undefined}
              onClick={interactive ? () => onSelectFinding((segFindings.find((f) => f.id === selectedFindingId) ?? segFindings[0]).id) : undefined}
              onKeyDown={
                interactive
                  ? (e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelectFinding(segFindings[0].id);
                      }
                    }
                  : undefined
              }
              className={cn(
                "flex gap-3 rounded-lg border border-transparent border-l-4 px-3 py-2.5",
                interactive ? cn("cursor-pointer", worst ? SEV_RING[worst.severity] : "") : "border-l-transparent",
                !interactive && seg.speaker === "customer" && "bg-subtle/50",
                isSelected && "vg-flash border-accent ring-2 ring-accent/30",
              )}
            >
              <div className={cn("mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full text-white", seg.speaker === "agent" ? "bg-accent" : "bg-ink-3")} aria-hidden>
                {seg.speaker === "agent" ? <Bot className="size-4" /> : <User className="size-4" />}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 text-xs text-ink-3">
                  <span className="font-semibold text-ink-2">{seg.speaker === "agent" ? agentLabel : "Customer"}</span>
                  <span className="tnum">{formatClock(seg.startSec)}</span>
                  <span className="font-mono text-[11px]" title="Segment ID">{seg.id.split("_").slice(-1)[0]}</span>
                  {interactive ? (
                    <span className="rounded bg-white/80 px-1.5 py-px text-[11px] font-medium text-ink-2 ring-1 ring-line">
                      {segFindings.length} finding{segFindings.length > 1 ? "s" : ""}
                    </span>
                  ) : null}
                </div>
                <p className="mt-0.5 text-[14px] leading-relaxed text-ink">
                  {pieces.map((p, i) =>
                    p.role ? (
                      <EvidenceHighlight key={i} role={p.role} selected={!!selected && p.findingIds.includes(selected.id)}>
                        {p.text}
                      </EvidenceHighlight>
                    ) : (
                      <React.Fragment key={i}>{p.text}</React.Fragment>
                    ),
                  )}
                </p>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

const rank = (s: Severity) => ({ critical: 4, high: 3, medium: 2, low: 1 })[s];
