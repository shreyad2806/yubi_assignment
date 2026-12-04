import type { Call, DateRangeKey, Severity } from "@/lib/types";
import { CALLS, ALL_FINDINGS, getFindings } from "@/lib/mock-data/calls";
import { NOW_ISO, POLICY_BY_ID } from "@/lib/mock-data/policies";
import { percentile } from "@/lib/utils";

export const RANGE_MS: Record<DateRangeKey, number> = {
  "24h": 86_400_000,
  "7d": 7 * 86_400_000,
  "14d": 14 * 86_400_000,
};
export const RANGE_LABEL: Record<DateRangeKey, string> = {
  "24h": "Last 24 hours",
  "7d": "Last 7 days",
  "14d": "Last 14 days",
};

const now = () => new Date(NOW_ISO).getTime();

export function callsInRange(range: DateRangeKey, offsetWindows = 0): Call[] {
  const end = now() - offsetWindows * RANGE_MS[range];
  const start = end - RANGE_MS[range];
  return CALLS.filter((c) => {
    const t = new Date(c.startedAt).getTime();
    return t > start && t <= end;
  });
}

export interface KpiSet {
  ingested: number;
  evaluated: number;
  violationRate: number;
  needsReview: number;
  p95Latency: number;
  errors: number;
}

export function kpis(calls: Call[]): KpiSet {
  const evaluated = calls.filter((c) => c.status !== "error");
  const violations = calls.filter((c) => c.status === "violation").length;
  const lat = evaluated.map((c) => c.evalLatencyMs).sort((a, b) => a - b);
  return {
    ingested: calls.length,
    evaluated: evaluated.length,
    violationRate: evaluated.length ? violations / evaluated.length : 0,
    needsReview: calls.filter((c) => c.status === "needs_review").length,
    p95Latency: percentile(lat, 95),
    errors: calls.length - evaluated.length,
  };
}

export interface DayBucket {
  day: string;
  label: string;
  passed: number;
  violation: number;
  needs_review: number;
  error: number;
  total: number;
  violationRate: number;
  p50: number;
  p95: number;
  p99: number;
}

export function dailyBuckets(calls: Call[]): DayBucket[] {
  const map = new Map<string, Call[]>();
  for (const c of calls) {
    const d = c.startedAt.slice(0, 10);
    map.set(d, [...(map.get(d) ?? []), c]);
  }
  return Array.from(map.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([day, list]) => {
      const count = (s: Call["status"]) => list.filter((c) => c.status === s).length;
      const lat = list.filter((c) => c.status !== "error").map((c) => c.evalLatencyMs).sort((a, b) => a - b);
      const evaluated = list.length - count("error");
      return {
        day,
        label: new Date(day + "T00:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }),
        passed: count("passed"),
        violation: count("violation"),
        needs_review: count("needs_review"),
        error: count("error"),
        total: list.length,
        violationRate: evaluated ? count("violation") / evaluated : 0,
        p50: percentile(lat, 50),
        p95: percentile(lat, 95),
        p99: percentile(lat, 99),
      };
    });
}

/** Hourly buckets, used for the 24h range. */
export function hourlyBuckets(calls: Call[]): DayBucket[] {
  const map = new Map<string, Call[]>();
  for (const c of calls) {
    const h = c.startedAt.slice(0, 13);
    map.set(h, [...(map.get(h) ?? []), c]);
  }
  return Array.from(map.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([hour, list]) => {
      const count = (s: Call["status"]) => list.filter((c) => c.status === s).length;
      const lat = list.map((c) => c.evalLatencyMs).sort((a, b) => a - b);
      return {
        day: hour,
        label: `${hour.slice(11, 13)}:00`,
        passed: count("passed"),
        violation: count("violation"),
        needs_review: count("needs_review"),
        error: count("error"),
        total: list.length,
        violationRate: list.length ? count("violation") / list.length : 0,
        p50: percentile(lat, 50),
        p95: percentile(lat, 95),
        p99: percentile(lat, 99),
      };
    });
}

export function findingsByCategory(calls: Call[]) {
  const ids = new Set(calls.map((c) => c.id));
  const counts = new Map<string, { violation: number; needs_review: number }>();
  for (const f of ALL_FINDINGS) {
    if (!ids.has(f.callId)) continue;
    if (f.outcome !== "violation" && f.outcome !== "needs_review") continue;
    const cat = POLICY_BY_ID[f.policyId].category;
    const cur = counts.get(cat) ?? { violation: 0, needs_review: 0 };
    cur[f.outcome]++;
    counts.set(cat, cur);
  }
  return Array.from(counts.entries())
    .map(([category, v]) => ({ category, ...v, total: v.violation + v.needs_review }))
    .sort((a, b) => b.total - a.total);
}

const SEV_ORDER: Severity[] = ["critical", "high", "medium", "low"];
export function recentHighSeverity(calls: Call[], limit = 6) {
  const rows = calls
    .filter((c) => c.status === "violation" && (c.highestSeverity === "critical" || c.highestSeverity === "high"))
    .flatMap((c) =>
      getFindings(c.id)
        .filter((f) => f.outcome === "violation" && (f.severity === "critical" || f.severity === "high"))
        .map((f) => ({ call: c, finding: f })),
    );
  rows.sort(
    (a, b) =>
      SEV_ORDER.indexOf(a.finding.severity) - SEV_ORDER.indexOf(b.finding.severity) ||
      b.call.startedAt.localeCompare(a.call.startedAt),
  );
  // Most recent first within the high-severity group
  rows.sort((a, b) => b.call.startedAt.localeCompare(a.call.startedAt));
  return rows.slice(0, limit);
}

export function delta(current: number, previous: number) {
  if (previous === 0) return null;
  return (current - previous) / previous;
}
