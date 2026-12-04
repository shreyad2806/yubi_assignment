"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { EvaluationRun, RunStage, RunStatus, RunTrigger } from "@/lib/types";
import { useDemo } from "@/components/DemoState";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { Modal } from "@/components/ui/Modal";
import { Pill } from "@/components/ui/badges";
import { Select } from "@/components/ui/fields";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Button } from "@/components/ui/Button";
import { EvaluationStageTimeline } from "./EvaluationStageTimeline";
import { RunEvaluationDialog } from "./RunEvaluationDialog";
import { listRuns } from "@/lib/api";
import { ILLUSTRATIVE_QUALITY } from "@/lib/mock-data/runs";
import { POLICY_BY_ID } from "@/lib/mock-data/policies";
import { useAsync } from "@/lib/useAsync";
import { formatDateTime, formatMs, formatPercent } from "@/lib/utils";
import { Play } from "lucide-react";

const STATUS_TONE: Record<RunStatus, "ok" | "warn" | "crit"> = { completed: "ok", partial: "warn", failed: "crit" };
const TRIGGER_LABEL: Record<RunTrigger, string> = { manual: "Manual", batch: "Batch", scheduled: "Scheduled" };

export function RunStatusPill({ status }: { status: RunStatus }) {
  return <Pill tone={STATUS_TONE[status]}>{status === "partial" ? "Partial" : status === "failed" ? "Failed" : "Completed"}</Pill>;
}

export function EvaluationsView() {
  const router = useRouter();
  const sp = useSearchParams();
  const { toast } = useDemo();
  const { data, isLoading, error, reload } = useAsync(listRuns, []);
  const [status, setStatus] = React.useState("");
  const [trigger, setTrigger] = React.useState("");
  const [retried, setRetried] = React.useState<Set<string>>(new Set());
  const [runOpen, setRunOpen] = React.useState(false);
  const selectedId = sp.get("run");

  const rows = React.useMemo(() => (data ?? []).filter((r) => (!status || r.status === status) && (!trigger || r.trigger === trigger)), [data, status, trigger]);
  const selected = data?.find((r) => r.id === selectedId) ?? null;

  const setRun = (id: string | null) => router.replace(id ? `/evaluations?run=${id}` : "/evaluations", { scroll: false });

  const columns = React.useMemo<ColumnDef<EvaluationRun, unknown>[]>(
    () => [
      { id: "id", accessorKey: "id", header: "Run ID", cell: ({ row }) => <span className="font-mono text-xs font-medium text-accent-strong">{row.original.id}</span> },
      { id: "createdAt", accessorKey: "createdAt", header: "Created at", cell: ({ row }) => <span className="tnum whitespace-nowrap">{formatDateTime(row.original.createdAt)}</span> },
      { id: "trigger", accessorKey: "trigger", header: "Trigger", cell: ({ row }) => TRIGGER_LABEL[row.original.trigger] },
      { id: "inputCount", accessorKey: "inputCount", header: "Inputs", meta: { align: "right" }, cell: ({ row }) => <span className="tnum">{row.original.inputCount}</span> },
      {
        id: "completed",
        accessorFn: (r) => r.completedCount,
        header: "Completed / failed",
        cell: ({ row }) => (
          <span className="tnum">
            {row.original.completedCount} / <span className={row.original.failedCount ? "font-medium text-crit" : ""}>{row.original.failedCount}</span>
          </span>
        ),
      },
      { id: "durationMs", accessorKey: "durationMs", header: "Duration", cell: ({ row }) => <span className="tnum">{formatMs(row.original.durationMs)}</span> },
      { id: "policySetVersion", accessorKey: "policySetVersion", header: "Policy version", cell: ({ row }) => <span className="font-mono text-xs">{row.original.policySetVersion}</span> },
      { id: "status", accessorKey: "status", header: "Status", cell: ({ row }) => <RunStatusPill status={row.original.status} /> },
    ],
    [],
  );

  const onRetry = (stage: RunStage) => {
    if (!selected) return;
    setRetried((s) => new Set(s).add(`${selected.id}:${stage.id}`));
    toast(`Retry of "${stage.name}" simulated. No job was queued — backend not connected.`);
  };

  const retriedForSelected = new Set(Array.from(retried).filter((k) => k.startsWith(`${selected?.id}:`)).map((k) => k.split(":")[1]));
  const q = ILLUSTRATIVE_QUALITY;

  return (
    <>
      <PageHeader
        title="Evaluations"
        description="Evaluation runs and pipeline quality · demo data"
        actions={
          <Button variant="primary" onClick={() => setRunOpen(true)}>
            <Play className="size-4" aria-hidden /> Run evaluation
          </Button>
        }
      />
      <Card>
        <div className="flex flex-wrap gap-2 border-b border-line p-3">
          <Select label="Status" value={status} onChange={setStatus} placeholder="Any status" className="w-40" options={[{ value: "completed", label: "Completed" }, { value: "partial", label: "Partial" }, { value: "failed", label: "Failed" }]} />
          <Select label="Trigger" value={trigger} onChange={setTrigger} placeholder="Any trigger" className="w-40" options={[{ value: "manual", label: "Manual" }, { value: "batch", label: "Batch" }, { value: "scheduled", label: "Scheduled" }]} />
          {status || trigger ? (
            <Button variant="ghost" size="sm" className="self-center" onClick={() => { setStatus(""); setTrigger(""); }}>
              Clear filters
            </Button>
          ) : null}
        </div>
        {error ? (
          <ErrorState title="Couldn't load runs" description={error.message} onRetry={reload} />
        ) : (
          <DataTable
            caption="Evaluation runs"
            columns={columns}
            data={rows}
            getRowId={(r) => r.id}
            rowLabel={(r) => `Open run ${r.id}`}
            onRowClick={(r) => setRun(r.id)}
            selectedId={selectedId}
            isLoading={isLoading && !data}
            pageSize={10}
            minWidth={860}
            empty={<EmptyState title="No runs match" description="Try clearing the filters." />}
          />
        )}
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Evaluation quality" description="Precision and recall per policy" actions={<Pill tone="warn">Illustrative</Pill>} />
          <div className="p-4">
            <p className="mb-3 rounded-md border border-warn-line bg-warn-soft px-3 py-2 text-xs text-warn">
              Illustrative values only. The demo workspace has no ground-truth labelled set; real precision/recall appear here only when labels exist (placeholder set size: {q.labelledSetSize}).
            </p>
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[380px] text-left text-[13px]">
                <caption className="sr-only">Illustrative precision and recall by policy</caption>
                <thead>
                  <tr className="border-b border-line text-xs uppercase tracking-wide text-ink-3">
                    <th scope="col" className="py-2 pr-2 font-semibold">Policy</th>
                    <th scope="col" className="px-2 py-2 text-right font-semibold">Precision</th>
                    <th scope="col" className="py-2 pl-2 text-right font-semibold">Recall</th>
                  </tr>
                </thead>
                <tbody>
                  {q.perPolicy.map((p) => (
                    <tr key={p.policyId} className="border-b border-line last:border-0">
                      <td className="py-2 pr-2">{POLICY_BY_ID[p.policyId].name}</td>
                      <td className="tnum px-2 py-2 text-right">{formatPercent(p.precision)}</td>
                      <td className="tnum py-2 pl-2 text-right">{formatPercent(p.recall)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
        <Card>
          <CardHeader title="Semantic confidence calibration" description="Predicted vs observed rate of true violations" actions={<Pill tone="warn">Illustrative</Pill>} />
          <div className="p-3" role="img" aria-label="Bar chart comparing predicted confidence to observed accuracy per confidence bin">
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <BarChart data={q.calibration} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke="#eceae4" vertical={false} />
                  <XAxis dataKey="bin" tick={{ fontSize: 11, fill: "#6a7186" }} tickLine={false} />
                  <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: "#6a7186" }} tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Legend iconType="square" wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="predicted" name="Mean confidence" fill="#b9b0f2" />
                  <Bar dataKey="observed" name="Observed rate" fill="#5b45e0" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Card>
      </div>

      <Modal
        open={!!selectedId && !isLoading}
        onClose={() => setRun(null)}
        variant="drawer"
        title={selected ? `Run ${selected.id}` : "Run not found"}
        description={selected ? `${TRIGGER_LABEL[selected.trigger]} · created ${formatDateTime(selected.createdAt)}` : undefined}
      >
        {selected ? (
          <div className="space-y-5">
            {selected.status !== "completed" ? (
              <div role="alert" className="rounded-md border border-warn-line bg-warn-soft px-3 py-2 text-[13px] text-warn">
                <strong className="font-semibold">{selected.status === "failed" ? "Run failed." : "Partial completion."}</strong> {selected.completedCount} of {selected.inputCount} calls completed; {selected.failedCount} recorded as evaluation_error (never as pass).
              </div>
            ) : null}
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
              <div><dt className="text-xs text-ink-3">Status</dt><dd className="mt-0.5"><RunStatusPill status={selected.status} /></dd></div>
              <div><dt className="text-xs text-ink-3">Duration</dt><dd className="mt-0.5">{formatMs(selected.durationMs)}</dd></div>
              <div><dt className="text-xs text-ink-3">Policy-set version</dt><dd className="mt-0.5 font-mono text-xs">{selected.policySetVersion}</dd></div>
              <div><dt className="text-xs text-ink-3">Idempotency</dt><dd className="mt-0.5"><Pill tone={selected.idempotencyStatus === "replayed" ? "warn" : "neutral"}>{selected.idempotencyStatus === "replayed" ? "Replayed (duplicate request)" : "Accepted (new)"}</Pill></dd></div>
              <div className="col-span-2"><dt className="text-xs text-ink-3">Idempotency key</dt><dd className="mt-0.5 break-all font-mono text-xs">{selected.idempotencyKey}</dd></div>
              <div><dt className="text-xs text-ink-3">Deterministic engine</dt><dd className="mt-0.5 font-mono text-xs">{selected.deterministicEngineVersion}</dd></div>
              <div><dt className="text-xs text-ink-3">Semantic evaluator</dt><dd className="mt-0.5 font-mono text-xs">{selected.semanticEvaluatorVersion}</dd></div>
            </dl>
            <div>
              <h3 className="mb-3 text-sm font-semibold text-ink">Stage timeline</h3>
              <EvaluationStageTimeline run={selected} retried={retriedForSelected} onRetry={onRetry} />
            </div>
          </div>
        ) : (
          <EmptyState title="Run not found" description="No run with this ID exists in the demo data." />
        )}
      </Modal>
      <RunEvaluationDialog open={runOpen} onClose={() => setRunOpen(false)} />
    </>
  );
}

