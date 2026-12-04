"use client";

import * as React from "react";
import type { Finding, Severity, TranscriptSegment } from "@/lib/types";
import { FindingCard } from "./FindingCard";
import { TranscriptViewer } from "./TranscriptViewer";
import { EmptyState } from "@/components/ui/states";
import { Card, CardHeader } from "@/components/ui/Card";
import { CheckCircle2 } from "lucide-react";

const ORDER: Severity[] = ["critical", "high", "medium", "low"];
const LABEL: Record<Severity, string> = { critical: "Critical", high: "High", medium: "Medium", low: "Low" };

interface Props {
  segments: TranscriptSegment[];
  findings: Finding[];
  agentLabel: string;
  initialFindingId?: string | null;
  onSelectionChange?: (id: string | null) => void;
}

/** Transcript ⇄ findings investigation surface. Selecting either side highlights the other. */
export function CallInvestigation({ segments, findings, agentLabel, initialFindingId = null, onSelectionChange }: Props) {
  const valid = initialFindingId && findings.some((f) => f.id === initialFindingId) ? initialFindingId : null;
  const [selected, setSelected] = React.useState<string | null>(valid);
  const [flash, setFlash] = React.useState(0);

  const select = React.useCallback(
    (id: string) => {
      setSelected(id);
      setFlash((n) => n + 1);
      onSelectionChange?.(id);
    },
    [onSelectionChange],
  );

  const grouped = ORDER.map((s) => ({ sev: s, items: findings.filter((f) => f.severity === s) })).filter((g) => g.items.length > 0);

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
      <section aria-labelledby="transcript-h" className="order-2 xl:order-1">
        <Card>
          <CardHeader id="transcript-h" title="Transcript" description={`${segments.length} segments · synthetic demo transcript`} />
          <div className="scroll-thin max-h-[70vh] overflow-y-auto p-3">
            <TranscriptViewer segments={segments} findings={findings} selectedFindingId={selected} onSelectFinding={select} flashToken={flash} agentLabel={agentLabel} />
          </div>
        </Card>
      </section>
      <section aria-labelledby="findings-h" className="order-1 xl:order-2">
        <Card className="xl:sticky xl:top-20">
          <CardHeader id="findings-h" title={`Findings (${findings.length})`} description="Select a finding to highlight its evidence." />
          <div className="scroll-thin max-h-[70vh] space-y-4 overflow-y-auto p-3">
            {findings.length === 0 ? (
              <EmptyState icon={<CheckCircle2 className="size-5 text-ok" aria-hidden />} title="No findings" description="All applicable policies passed for this call." className="py-8" />
            ) : (
              grouped.map((g) => (
                <div key={g.sev}>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-3">
                    {LABEL[g.sev]} · {g.items.length}
                  </h3>
                  <div className="space-y-2">
                    {g.items.map((f) => (
                      <FindingCard key={f.id} finding={f} selected={selected === f.id} segments={segments} onSelect={() => select(f.id)} />
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </section>
    </div>
  );
}
