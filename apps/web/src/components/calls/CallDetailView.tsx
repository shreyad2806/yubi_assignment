"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, CheckCheck, FileDown } from "lucide-react";
import { useDemo } from "@/components/DemoState";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Pill, SeverityBadge, StatusBadge } from "@/components/ui/badges";
import { Tabs } from "@/components/ui/Tabs";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/states";
import { CallInvestigation } from "./CallInvestigation";
import { getCallDetail } from "@/lib/api";
import { agentLabel } from "@/lib/mock-data/calls";
import { POLICY_BY_ID } from "@/lib/mock-data/policies";
import { useAsync } from "@/lib/useAsync";
import { downloadTextFile, formatDateTime, formatDuration, formatMs, formatTime } from "@/lib/utils";

function Meta({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium text-ink-3">{label}</dt>
      <dd className="mt-0.5 text-[13px] text-ink">{children}</dd>
    </div>
  );
}

export function CallDetailView({ callId }: { callId: string }) {
  const sp = useSearchParams();
  const { reviewed, markReviewed, toast } = useDemo();
  const { data, isLoading, error, reload } = useAsync(() => getCallDetail(callId), [callId]);
  const [tab, setTab] = React.useState("investigation");

  if (error) return <ErrorState title="Couldn't load call" description={error.message} onRetry={reload} />;
  if (isLoading || !data) {
    return (
      <div aria-busy="true">
        <Skeleton className="mb-4 h-16" />
        <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      </div>
    );
  }
  const { call, segments, findings, run } = data;
  const isReviewed = reviewed.has(call.id);
  const errors = findings.filter((f) => f.outcome === "evaluation_error");

  const exportReport = () => {
    const report = {
      demo: true,
      call: { id: call.id, startedAt: call.startedAt, agent: call.agentId, durationSec: call.durationSec, status: call.status },
      evaluation: { runId: call.runId, policySetVersion: call.policySetVersion },
      findings: findings.map((f) => ({ policyId: f.policyId, policyVersion: f.policyVersion, outcome: f.outcome, severity: f.severity, evaluator: f.evaluator, confidence: f.confidence, rationale: f.rationale, evidence: f.evidence })),
    };
    downloadTextFile(`${call.id}-report-demo.json`, JSON.stringify(report, null, 2), "application/json");
    toast("Report downloaded (client-side demo export; no server record created).", "success");
  };

  return (
    <>
      <Link href="/calls" className="mb-3 inline-flex items-center gap-1 text-[13px] font-medium text-ink-3 hover:text-ink">
        <ArrowLeft className="size-3.5" aria-hidden /> All calls
      </Link>
      <PageHeader
        title={<span className="font-mono text-lg">{call.id}</span>}
        description={`${formatDateTime(call.startedAt)} · ${agentLabel(call.agentId)} · ${formatDuration(call.durationSec)}`}
        actions={
          <>
            <StatusBadge status={call.status} className="text-[13px]" />
            <SeverityBadge severity={call.highestSeverity} className="text-[13px]" />
            <Button
              onClick={() => {
                markReviewed(call.id);
                toast(`Marked ${call.id} as reviewed — demo only, not persisted.`, "success");
              }}
              disabled={isReviewed}
            >
              <CheckCheck className="size-4" aria-hidden />
              {isReviewed ? "Reviewed" : "Mark reviewed"}
            </Button>
            <Button onClick={exportReport}>
              <FileDown className="size-4" aria-hidden />
              Export report
            </Button>
          </>
        }
      />

      {errors.length > 0 || run?.status === "partial" || run?.status === "failed" ? (
        <div role="alert" className="mb-4 rounded-md border border-line-strong bg-grey-soft px-3 py-2 text-[13px] text-ink-2">
          <strong className="font-semibold">Partial evaluation.</strong> {errors.length} policy check{errors.length === 1 ? "" : "s"} did not complete. Missing results are shown as evaluation errors — they are not treated as passes.
        </div>
      ) : null}

      <Tabs
        label="Call sections"
        idPrefix="call"
        value={tab}
        onChange={setTab}
        tabs={[
          { id: "investigation", label: "Investigation", count: findings.length },
          { id: "metadata", label: "Evaluation metadata" },
        ]}
        className="mb-4"
      />

      {tab === "investigation" ? (
        <div role="tabpanel" id="call-panel-investigation" aria-labelledby="call-investigation">
          <CallInvestigation
            segments={segments}
            findings={findings}
            agentLabel={agentLabel(call.agentId)}
            initialFindingId={sp.get("finding")}
            onSelectionChange={(id) => {
              const url = new URL(window.location.href);
              if (id) url.searchParams.set("finding", id);
              window.history.replaceState(null, "", url);
            }}
          />
        </div>
      ) : (
        <div role="tabpanel" id="call-panel-metadata" aria-labelledby="call-metadata" className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Evaluation run" />
            {run ? (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-3 p-4">
                <Meta label="Run ID">
                  <Link href={`/evaluations?run=${run.id}`} className="font-mono text-xs text-accent-strong hover:underline">
                    {run.id}
                  </Link>
                </Meta>
                <Meta label="Run status">
                  <Pill tone={run.status === "completed" ? "ok" : run.status === "partial" ? "warn" : "crit"}>{run.status}</Pill>
                </Meta>
                <Meta label="Policy-set version">
                  <span className="font-mono text-xs">{call.policySetVersion}</span>
                </Meta>
                <Meta label="Per-call latency">{formatMs(call.evalLatencyMs)}</Meta>
                <Meta label="Run started">{formatTime(run.createdAt)}</Meta>
                <Meta label="Run ended">{formatTime(run.endedAt)}</Meta>
                <Meta label="Deterministic engine">
                  <span className="font-mono text-xs">{run.deterministicEngineVersion}</span>
                </Meta>
                <Meta label="Semantic evaluator">
                  <span className="font-mono text-xs">{run.semanticEvaluatorVersion}</span>
                </Meta>
              </dl>
            ) : (
              <EmptyState title="No run metadata" />
            )}
          </Card>
          <Card>
            <CardHeader title="Call" />
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 p-4">
              <Meta label="Customer reference">
                <span className="font-mono text-xs">{call.customerRef}</span>
              </Meta>
              <Meta label="Channel">{call.channel}</Meta>
              <Meta label="Agent">{agentLabel(call.agentId)}</Meta>
              <Meta label="Started">{formatDateTime(call.startedAt)}</Meta>
              <Meta label="Duration">{formatDuration(call.durationSec)}</Meta>
              <Meta label="Segments">{segments.length}</Meta>
            </dl>
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader title="Policy versions applied to findings" />
            {findings.length === 0 ? (
              <p className="p-4 text-sm text-ink-3">No findings recorded for this call.</p>
            ) : (
              <ul className="divide-y divide-line">
                {findings.map((f) => (
                  <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-[13px]">
                    <span>
                      {POLICY_BY_ID[f.policyId].name} <span className="font-mono text-xs text-ink-3">{f.policyId} · {f.policyVersion}</span>
                    </span>
                    <span className="text-ink-3">{f.evaluator === "deterministic" ? `Rule ${f.ruleId}` : `Semantic · ${(POLICY_BY_ID[f.policyId].rule.kind === "semantic" && POLICY_BY_ID[f.policyId].rule) ? (POLICY_BY_ID[f.policyId].rule as { promptVersion: string }).promptVersion : ""}`}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </>
  );
}
