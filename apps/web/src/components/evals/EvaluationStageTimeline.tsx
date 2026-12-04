"use client";

import { AlertTriangle, CheckCircle2, MinusCircle, RotateCw, XCircle } from "lucide-react";
import type { EvaluationRun, RunStage, StageStatus } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { cn, formatMs } from "@/lib/utils";

const ICON: Record<StageStatus, { Icon: typeof CheckCircle2; cls: string; label: string }> = {
  succeeded: { Icon: CheckCircle2, cls: "text-ok", label: "Succeeded" },
  partial: { Icon: AlertTriangle, cls: "text-warn", label: "Partial" },
  failed: { Icon: XCircle, cls: "text-crit", label: "Failed" },
  skipped: { Icon: MinusCircle, cls: "text-ink-3", label: "Skipped" },
};

interface Props {
  run: EvaluationRun;
  retried: Set<string>;
  onRetry: (stage: RunStage) => void;
}

export function EvaluationStageTimeline({ run, retried, onRetry }: Props) {
  const total = run.stages.reduce((s, x) => s + x.durationMs, 0) || 1;
  return (
    <ol className="relative space-y-0" aria-label="Evaluation stages">
      {run.stages.map((st, i) => {
        const { Icon, cls, label } = ICON[st.status];
        const needsRetry = st.status === "failed" || st.status === "partial";
        const wasRetried = retried.has(st.id);
        return (
          <li key={st.id} className="relative flex gap-3 pb-4 last:pb-0" data-stage={st.id} data-status={st.status}>
            {i < run.stages.length - 1 ? <span className="absolute left-[11px] top-6 h-[calc(100%-12px)] w-px bg-line-strong" aria-hidden /> : null}
            <Icon className={cn("relative z-10 mt-0.5 size-6 shrink-0 rounded-full bg-surface", cls)} aria-hidden />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <p className="text-sm font-medium text-ink">
                  {st.name} <span className={cn("ml-1 text-xs font-medium", cls)}>{label}</span>
                </p>
                <p className="tnum text-xs text-ink-3">
                  {formatMs(st.durationMs)} · {st.errorCount} error{st.errorCount === 1 ? "" : "s"}
                </p>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-subtle" aria-hidden>
                <div className={cn("h-full rounded-full", st.status === "failed" ? "bg-crit" : st.status === "partial" ? "bg-warn" : "bg-accent/70")} style={{ width: `${Math.max(2, (st.durationMs / total) * 100)}%` }} />
              </div>
              {st.note ? <p className="mt-1.5 text-xs text-ink-3">{st.note}</p> : null}
              {needsRetry ? (
                <div className="mt-2">
                  {st.retryable ? (
                    <Button size="sm" onClick={() => onRetry(st)} disabled={wasRetried}>
                      <RotateCw className="size-3.5" aria-hidden />
                      {wasRetried ? "Retry requested (simulated)" : `Retry ${st.name.toLowerCase()}`}
                    </Button>
                  ) : (
                    <p className="text-xs text-ink-3">This stage is not retryable.</p>
                  )}
                </div>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
