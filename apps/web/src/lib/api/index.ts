/**
 * Typed service layer. Today every function resolves from local demo fixtures;
 * when the backend exists, swap the bodies for fetch() calls against the shared contracts.
 * Components must only import from here, never from lib/mock-data directly (except constants).
 */
import type { AuditEvent, Call, DateRangeKey, EvaluationRun, Finding, Policy, TranscriptSegment } from "@/lib/types";
import { AUDIT_EVENTS, CALL_BY_ID, getFindings, getSegments, RUN_BY_ID, RUNS } from "@/lib/mock-data";
import { dailyBuckets, callsInRange, delta, findingsByCategory, hourlyBuckets, kpis, recentHighSeverity } from "@/lib/metrics";
import { applyFilters, type CallFilters } from "@/lib/calls-filter";
import { CALLS } from "@/lib/mock-data/calls";

const LATENCY_MS = process.env.NODE_ENV === "test" ? 0 : 220;
const wait = <T,>(v: T) => new Promise<T>((res) => setTimeout(() => res(v), LATENCY_MS));

export async function getOverview(range: DateRangeKey) {
  const calls = callsInRange(range);
  // The demo dataset only covers 14 days, so a previous-period comparison exists for 24h and 7d only.
  const prevCalls = range === "14d" ? null : callsInRange(range, 1);
  const cur = kpis(calls);
  const prev = prevCalls ? kpis(prevCalls) : null;
  const buckets = range === "24h" ? hourlyBuckets(calls) : dailyBuckets(calls);
  const daily = dailyBuckets(callsInRange("14d"));
  return wait({
    range,
    kpis: cur,
    deltas: prev
      ? {
          ingested: delta(cur.ingested, prev.ingested),
          evaluated: delta(cur.evaluated, prev.evaluated),
          violationRate: cur.violationRate - prev.violationRate,
          needsReview: delta(cur.needsReview, prev.needsReview),
          p95Latency: delta(cur.p95Latency, prev.p95Latency),
        }
      : null,
    buckets,
    sparks: {
      ingested: daily.map((d) => d.total),
      evaluated: daily.map((d) => d.total - d.error),
      violationRate: daily.map((d) => d.violationRate),
      needsReview: daily.map((d) => d.needs_review),
      p95Latency: daily.map((d) => d.p95),
    },
    categories: findingsByCategory(calls),
    recent: recentHighSeverity(calls, 6),
  });
}

export async function listCalls(filters: CallFilters): Promise<{ rows: Call[]; total: number; all: Call[] }> {
  const all = applyFilters(CALLS, filters);
  const start = (filters.page - 1) * filters.size;
  return wait({ rows: all.slice(start, start + filters.size), total: all.length, all });
}

export interface CallDetail {
  call: Call;
  segments: TranscriptSegment[];
  findings: Finding[];
  run: EvaluationRun | null;
}

export async function getCallDetail(id: string): Promise<CallDetail | null> {
  const call = CALL_BY_ID.get(id);
  if (!call) return wait(null);
  return wait({ call, segments: getSegments(id), findings: getFindings(id), run: RUN_BY_ID.get(call.runId) ?? null });
}

export async function listRuns(): Promise<EvaluationRun[]> {
  return wait(RUNS);
}

export async function listAuditEvents(): Promise<AuditEvent[]> {
  return wait(AUDIT_EVENTS);
}

export type { Policy };

// Live, workspace-scoped HTTP client for screens migrated in Stage 8.
export { ApiError, voiceguardApi } from "./client";
export type {
  ApiAuditEvent,
  ApiCallSummary,
  ApiEvaluation,
  ApiEvidence,
  ApiFinding,
  ApiPolicy,
  ApiPolicySummary,
  CallInvestigation,
  DashboardSummary,
  DashboardTrend,
  Page,
} from "./client";
