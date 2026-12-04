import type { AuditEvent } from "@/lib/types";
import { CALLS } from "./calls";
import { POLICIES } from "./policies";
import { RUNS } from "./runs";
import { hex, mulberry32 } from "./rng";

function buildAudit(): AuditEvent[] {
  const r = mulberry32(4242);
  const events: AuditEvent[] = [];
  const mk = (e: Omit<AuditEvent, "id" | "correlationId">, corr?: string): AuditEvent => ({
    ...e,
    id: `aud_${hex(r, 12)}`,
    correlationId: corr ?? `corr_${hex(r, 10)}`,
  });

  for (const run of RUNS) {
    const corr = `corr_${hex(r, 10)}`;
    events.push(
      mk(
        {
          timestamp: run.createdAt,
          actor: run.trigger === "manual" ? { name: "s.desai@northwind.example", kind: "user" } : { name: "scheduler", kind: "service" },
          event: "evaluation.run.started",
          entity: { type: "run", id: run.id },
          policyVersion: run.policySetVersion,
          evaluatorVersion: run.semanticEvaluatorVersion,
          result: "success",
          before: null,
          after: { trigger: run.trigger, inputCount: run.inputCount },
          note: null,
        },
        corr,
      ),
      mk(
        {
          timestamp: run.endedAt,
          actor: { name: "evaluation-orchestrator", kind: "service" },
          event: run.status === "completed" ? "evaluation.run.completed" : "evaluation.run.partial",
          entity: { type: "run", id: run.id },
          policyVersion: run.policySetVersion,
          evaluatorVersion: run.semanticEvaluatorVersion,
          result: run.status === "failed" ? "failure" : "success",
          before: null,
          after: { status: run.status, completed: run.completedCount, failed: run.failedCount },
          note: run.failedCount ? "Errored calls are recorded as evaluation_error, never as pass." : null,
        },
        corr,
      ),
    );
  }

  for (const p of POLICIES) {
    p.history.forEach((h, i) => {
      if (new Date(h.effectiveFrom) < new Date("2026-11-19T00:00:00Z")) return;
      events.push(
        mk({
          timestamp: h.effectiveFrom,
          actor: { name: h.author, kind: "user" },
          event: "policy.updated",
          entity: { type: "policy", id: p.id },
          policyVersion: h.version,
          evaluatorVersion: null,
          result: "success",
          before: { version: p.history[i - 1]?.version ?? null },
          after: { version: h.version, summary: h.summary },
          note: p.name,
        }),
      );
    });
  }

  const flagged = CALLS.filter((c) => c.status === "violation" && c.highestSeverity === "critical").slice(0, 4);
  flagged.forEach((c, i) => {
    events.push(
      mk({
        timestamp: new Date(new Date(c.startedAt).getTime() + (40 + i * 7) * 60_000).toISOString().replace(/\.\d{3}Z$/, "Z"),
        actor: { name: "a.rao@northwind.example", kind: "user" },
        event: "call.reviewed",
        entity: { type: "call", id: c.id },
        policyVersion: null,
        evaluatorVersion: null,
        result: "success",
        before: { reviewed: false },
        after: { reviewed: true },
        note: null,
      }),
    );
  });

  events.push(
    mk({
      timestamp: "2026-12-02T10:22:00Z",
      actor: { name: "s.desai@northwind.example", kind: "user" },
      event: "report.exported",
      entity: { type: "report", id: "rpt_weekly_2026w48" },
      policyVersion: null,
      evaluatorVersion: null,
      result: "success",
      before: null,
      after: { format: "csv", rows: 66 },
      note: null,
    }),
    mk({
      timestamp: "2026-12-02T16:05:00Z",
      actor: { name: "viewer@northwind.example", kind: "user" },
      event: "policy.disabled",
      entity: { type: "policy", id: "POL-008" },
      policyVersion: "v1",
      evaluatorVersion: null,
      result: "denied",
      before: { enabled: true },
      after: { enabled: false },
      note: "Denied: role 'viewer' cannot change hard-invariant policies.",
    }),
    mk({
      timestamp: "2026-11-30T09:00:00Z",
      actor: { name: "a.rao@northwind.example", kind: "user" },
      event: "settings.updated",
      entity: { type: "workspace", id: "ws_northwind_demo" },
      policyVersion: null,
      evaluatorVersion: null,
      result: "success",
      before: { retentionDays: 60 },
      after: { retentionDays: 90 },
      note: null,
    }),
  );

  return events.sort((a, b) => b.timestamp.localeCompare(a.timestamp));
}

export const AUDIT_EVENTS: AuditEvent[] = buildAudit();
