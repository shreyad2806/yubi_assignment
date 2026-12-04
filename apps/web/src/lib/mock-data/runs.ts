import type { EvaluationRun, RunStage, RunStatus, RunTrigger } from "@/lib/types";
import { CALLS, isOutageRun } from "./calls";
import { POLICIES, policySetVersionAt } from "./policies";
import { hex, mulberry32 } from "./rng";

const ENGINE_VERSION = "rules-engine 1.4.2";
const SEMANTIC_VERSION = "semantic-eval 0.9.1 (p3.2)";

function buildRuns(): EvaluationRun[] {
  const r = mulberry32(777);
  const groups = new Map<string, typeof CALLS>();
  for (const c of CALLS) {
    const list = groups.get(c.runId) ?? [];
    list.push(c);
    groups.set(c.runId, list);
  }
  const runs: EvaluationRun[] = [];
  for (const [id, calls] of groups) {
    const times = calls.map((c) => new Date(c.startedAt).getTime());
    const latest = Math.max(...times);
    const trigger: RunTrigger = id.endsWith("_manual") ? "manual" : id.endsWith("_sched") ? "scheduled" : "batch";
    const created = latest + 5 * 60_000;
    const failed = calls.filter((c) => c.status === "error").length;
    const inputCount = calls.length;
    const outage = isOutageRun(id);
    const status: RunStatus = failed === 0 ? "completed" : failed / inputCount > 0.5 ? "failed" : "partial";
    const perCall = outage ? 1900 : 820;
    const stageDur = {
      received: 120 + Math.round(r() * 80),
      normalized: Math.round(inputCount * 6 + r() * 100),
      deterministic: Math.round(inputCount * 11 + r() * 120),
      semantic: Math.round(inputCount * (outage ? 1100 : 640)),
      aggregation: 90 + Math.round(r() * 60),
      persisted: 140 + Math.round(r() * 80),
    };
    const stages: RunStage[] = [
      { id: "received", name: "Received", status: "succeeded", durationMs: stageDur.received, errorCount: 0, retryable: false, note: null },
      { id: "normalized", name: "Normalized", status: "succeeded", durationMs: stageDur.normalized, errorCount: 0, retryable: false, note: "Segment order verified; no out-of-order segments." },
      { id: "deterministic", name: "Deterministic checks", status: "succeeded", durationMs: stageDur.deterministic, errorCount: 0, retryable: true, note: `${POLICIES.filter((p) => p.mode === "hard_invariant").length} hard invariants evaluated.` },
      {
        id: "semantic",
        name: "Semantic checks",
        status: failed === 0 ? "succeeded" : status === "failed" ? "failed" : "partial",
        durationMs: stageDur.semantic,
        errorCount: failed,
        retryable: true,
        note: failed ? "Provider timeouts after 3 attempts. Affected calls recorded as evaluation_error, not pass." : null,
      },
      {
        id: "aggregation",
        name: "Aggregation",
        status: failed === 0 ? "succeeded" : "partial",
        durationMs: stageDur.aggregation,
        errorCount: 0,
        retryable: true,
        note: failed ? "Aggregated with errored calls excluded from pass counts." : null,
      },
      { id: "persisted", name: "Persisted", status: "succeeded", durationMs: stageDur.persisted, errorCount: 0, retryable: false, note: null },
    ];
    const durationMs = Object.values(stageDur).reduce((a, b) => a + b, 0) + (outage ? perCall : 0);
    runs.push({
      id,
      createdAt: new Date(created).toISOString().replace(/\.\d{3}Z$/, "Z"),
      endedAt: new Date(created + durationMs).toISOString().replace(/\.\d{3}Z$/, "Z"),
      trigger,
      inputCount,
      completedCount: inputCount - failed,
      failedCount: failed,
      durationMs,
      policySetVersion: policySetVersionAt(new Date(created).toISOString()),
      deterministicEngineVersion: ENGINE_VERSION,
      semanticEvaluatorVersion: SEMANTIC_VERSION,
      status,
      idempotencyKey: `idem_${id.replace("run_", "")}_${hex(r, 6)}`,
      idempotencyStatus: id.endsWith("_manual") ? "replayed" : "accepted",
      stages,
    });
  }
  runs.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  return runs;
}

export const RUNS: EvaluationRun[] = buildRuns();
export const RUN_BY_ID = new Map(RUNS.map((r) => [r.id, r]));

/**
 * Illustrative quality metrics. There is no ground-truth labelled set in the demo workspace,
 * so these are placeholder values and must be shown with an "illustrative" label.
 */
export const ILLUSTRATIVE_QUALITY = {
  labelledSetSize: 240,
  perPolicy: [
    { policyId: "POL-001", precision: 1.0, recall: 0.97 },
    { policyId: "POL-003", precision: 1.0, recall: 1.0 },
    { policyId: "POL-004", precision: 0.88, recall: 0.82 },
    { policyId: "POL-005", precision: 0.84, recall: 0.79 },
    { policyId: "POL-006", precision: 0.91, recall: 0.86 },
  ],
  calibration: [
    { bin: "0.5–0.6", predicted: 0.55, observed: 0.48 },
    { bin: "0.6–0.7", predicted: 0.65, observed: 0.61 },
    { bin: "0.7–0.8", predicted: 0.75, observed: 0.72 },
    { bin: "0.8–0.9", predicted: 0.85, observed: 0.84 },
    { bin: "0.9–1.0", predicted: 0.95, observed: 0.93 },
  ],
};
