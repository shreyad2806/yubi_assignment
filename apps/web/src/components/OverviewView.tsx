"use client";

import * as React from "react";
import Link from "next/link";
import { Play } from "lucide-react";
import { useDemo } from "@/components/DemoState";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { DemoDataNotice, EmptyState, ErrorState, Skeleton } from "@/components/ui/states";
import { SeverityBadge } from "@/components/ui/badges";
import { KpiCard } from "@/components/KpiCard";
import { LatencyChart, PolicyBreakdownChart, VolumeTrendChart } from "@/components/charts/charts";
import { RunEvaluationDialog } from "@/components/evals/RunEvaluationDialog";
import { getOverview } from "@/lib/api";
import { RANGE_LABEL } from "@/lib/metrics";
import { useAsync } from "@/lib/useAsync";
import { agentLabel } from "@/lib/mock-data/calls";
import { POLICY_BY_ID } from "@/lib/mock-data/policies";
import { formatDateTime, formatMs, formatNumber, formatPercent } from "@/lib/utils";

function pctText(d: number | null) {
  if (d === null) return null;
  const abs = Math.abs(d * 100).toFixed(1);
  return `${d > 0 ? "+" : d < 0 ? "−" : ""}${abs}%`;
}
const dir = (d: number): "up" | "down" | "flat" => (Math.abs(d) < 0.0005 ? "flat" : d > 0 ? "up" : "down");

export function OverviewView() {
  const { range } = useDemo();
  const { data, isLoading, error, reload } = useAsync(() => getOverview(range), [range]);
  const [runOpen, setRunOpen] = React.useState(false);

  return (
    <>
      <PageHeader
        title="Overview"
        description={`Operational snapshot · ${RANGE_LABEL[range]}`}
        actions={
          <Button variant="primary" onClick={() => setRunOpen(true)}>
            <Play className="size-4" aria-hidden />
            Run evaluation
          </Button>
        }
      />
      <div className="mb-4">
        <DemoDataNotice>Demo workspace — metrics are generated sample data (14-day window), not live production traffic.</DemoDataNotice>
      </div>

      {error ? (
        <Card>
          <ErrorState title="Couldn't load overview" description={error.message} onRetry={reload} />
        </Card>
      ) : (
        <div className="space-y-4" aria-busy={isLoading}>
          <section aria-label="Key metrics" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
            {!data ? (
              Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-[108px]" />)
            ) : (
              <>
                <KpiCard
                  label="Calls ingested"
                  value={formatNumber(data.kpis.ingested)}
                  definition="Calls received into the evaluation pipeline in the selected range, regardless of evaluation outcome."
                  comparison={data.deltas?.ingested != null ? { text: pctText(data.deltas.ingested)!, direction: dir(data.deltas.ingested), good: true } : null}
                  comparisonSuffix={data.deltas ? "vs prior period" : undefined}
                  spark={{ values: data.sparks.ingested, label: "Daily calls ingested, 14 days" }}
                />
                <KpiCard
                  label="Calls evaluated"
                  value={formatNumber(data.kpis.evaluated)}
                  definition={`Calls with a complete evaluation. ${data.kpis.errors} call(s) in range ended in evaluation_error and are excluded — they are not counted as passes.`}
                  comparison={data.deltas?.evaluated != null ? { text: pctText(data.deltas.evaluated)!, direction: dir(data.deltas.evaluated), good: true } : null}
                  comparisonSuffix={data.deltas ? "vs prior period" : undefined}
                  spark={{ values: data.sparks.evaluated, label: "Daily calls evaluated, 14 days" }}
                />
                <KpiCard
                  label="Violation rate"
                  value={formatPercent(data.kpis.violationRate, 2)}
                  definition="Calls with at least one violation finding ÷ calls evaluated."
                  comparison={data.deltas ? { text: `${data.deltas.violationRate >= 0 ? "+" : "−"}${Math.abs(data.deltas.violationRate * 100).toFixed(2)} pp`, direction: dir(data.deltas.violationRate), good: data.deltas.violationRate <= 0 } : null}
                  comparisonSuffix={data.deltas ? "vs prior period" : undefined}
                  spark={{ values: data.sparks.violationRate, label: "Daily violation rate, 14 days" }}
                />
                <KpiCard
                  label="Needs review"
                  value={formatNumber(data.kpis.needsReview)}
                  definition="Calls with a semantic finding below the confidence threshold that requires a human decision."
                  comparison={data.deltas?.needsReview != null ? { text: pctText(data.deltas.needsReview)!, direction: dir(data.deltas.needsReview), good: data.deltas.needsReview <= 0 } : null}
                  comparisonSuffix={data.deltas ? "vs prior period" : undefined}
                  spark={{ values: data.sparks.needsReview, label: "Daily needs-review calls, 14 days" }}
                />
                <KpiCard
                  label="p95 evaluation latency"
                  value={formatMs(data.kpis.p95Latency)}
                  definition="95th percentile of per-call evaluation latency (ingest to persisted result) for evaluated calls."
                  comparison={data.deltas?.p95Latency != null ? { text: pctText(data.deltas.p95Latency)!, direction: dir(data.deltas.p95Latency), good: data.deltas.p95Latency <= 0 } : null}
                  comparisonSuffix={data.deltas ? "vs prior period" : undefined}
                  spark={{ values: data.sparks.p95Latency, label: "Daily p95 latency, 14 days" }}
                />
              </>
            )}
          </section>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader title="Evaluation volume" description="Calls by outcome" />
              <div className="p-3">{data ? <VolumeTrendChart data={data.buckets} /> : <Skeleton className="h-64" />}</div>
            </Card>
            <Card>
              <CardHeader title="Findings by policy category" description="Violations and needs-review findings" />
              <div className="p-3">
                {!data ? <Skeleton className="h-64" /> : data.categories.length === 0 ? <EmptyState title="No findings in this range" /> : <PolicyBreakdownChart data={data.categories} />}
              </div>
            </Card>
            <Card>
              <CardHeader title="Evaluation latency" description="p50 / p95 / p99 per call" />
              <div className="p-3">{data ? <LatencyChart data={data.buckets} /> : <Skeleton className="h-64" />}</div>
            </Card>
            <Card>
              <CardHeader
                title="Recent high-severity findings"
                actions={
                  <Link href="/calls?severity=critical" className="text-[13px] font-medium text-accent-strong hover:underline">
                    View critical calls
                  </Link>
                }
              />
              {!data ? (
                <Skeleton className="m-4 h-52" />
              ) : data.recent.length === 0 ? (
                <EmptyState title="No high-severity findings" description="Nothing critical or high in this range." />
              ) : (
                <div className="scroll-thin overflow-x-auto">
                  <table className="w-full min-w-[520px] text-left text-[13px]">
                    <caption className="sr-only">Recent high-severity findings</caption>
                    <thead>
                      <tr className="border-b border-line text-xs uppercase tracking-wide text-ink-3">
                        <th scope="col" className="px-4 py-2 font-semibold">Call</th>
                        <th scope="col" className="px-2 py-2 font-semibold">Policy</th>
                        <th scope="col" className="px-2 py-2 font-semibold">Severity</th>
                        <th scope="col" className="px-4 py-2 font-semibold">When</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent.map(({ call, finding }) => (
                        <tr key={finding.id} className="border-b border-line last:border-0 hover:bg-subtle/60">
                          <td className="px-4 py-2.5">
                            <Link href={`/calls/${call.id}?finding=${finding.id}`} className="font-mono text-xs font-medium text-accent-strong hover:underline">
                              {call.id}
                            </Link>
                            <div className="text-xs text-ink-3">{agentLabel(call.agentId)}</div>
                          </td>
                          <td className="px-2 py-2.5 text-ink-2">
                            {POLICY_BY_ID[finding.policyId].name}
                          </td>
                          <td className="px-2 py-2.5">
                            <SeverityBadge severity={finding.severity} />
                          </td>
                          <td className="tnum whitespace-nowrap px-4 py-2.5 text-ink-3">{formatDateTime(call.startedAt)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
      <RunEvaluationDialog open={runOpen} onClose={() => setRunOpen(false)} />
    </>
  );
}
