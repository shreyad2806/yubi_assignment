import type { Call, CallStatus, Severity } from "@/lib/types";
import { CALLS, getFindings, transcriptContains } from "@/lib/mock-data/calls";
import { POLICY_BY_ID } from "@/lib/mock-data/policies";
import { NOW_ISO } from "@/lib/mock-data/policies";

export type SortKey = "id" | "startedAt" | "agentId" | "durationSec" | "channel" | "status" | "findingsCount" | "highestSeverity";

export interface CallFilters {
  q: string;
  agent: string;
  status: CallStatus | "";
  severity: Severity | "";
  category: string;
  range: "all" | "24h" | "7d";
  sort: SortKey;
  dir: "asc" | "desc";
  page: number;
  size: number;
}

export const DEFAULT_FILTERS: CallFilters = {
  q: "",
  agent: "",
  status: "",
  severity: "",
  category: "",
  range: "all",
  sort: "startedAt",
  dir: "desc",
  page: 1,
  size: 15,
};

const STATUSES: CallStatus[] = ["passed", "violation", "needs_review", "error"];
const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
const SORTS: SortKey[] = ["id", "startedAt", "agentId", "durationSec", "channel", "status", "findingsCount", "highestSeverity"];

type Params = Record<string, string | string[] | undefined> | URLSearchParams;
const get = (p: Params, k: string) => {
  if (p instanceof URLSearchParams) return p.get(k) ?? undefined;
  const v = p[k];
  return Array.isArray(v) ? v[0] : v;
};

export function parseFilters(params: Params): CallFilters {
  const status = get(params, "status") as CallStatus | undefined;
  const severity = get(params, "severity") as Severity | undefined;
  const sort = get(params, "sort") as SortKey | undefined;
  const range = get(params, "range");
  const page = Number(get(params, "page") ?? 1);
  const size = Number(get(params, "size") ?? DEFAULT_FILTERS.size);
  return {
    q: get(params, "q") ?? "",
    agent: get(params, "agent") ?? "",
    status: status && STATUSES.includes(status) ? status : "",
    severity: severity && SEVERITIES.includes(severity) ? severity : "",
    category: get(params, "category") ?? "",
    range: range === "24h" || range === "7d" ? range : "all",
    sort: sort && SORTS.includes(sort) ? sort : DEFAULT_FILTERS.sort,
    dir: get(params, "dir") === "asc" ? "asc" : "desc",
    page: Number.isFinite(page) && page > 0 ? Math.floor(page) : 1,
    size: [15, 25, 50].includes(size) ? size : DEFAULT_FILTERS.size,
  };
}

/** Serialise only non-default values so URLs stay short. */
export function serializeFilters(f: CallFilters): string {
  const sp = new URLSearchParams();
  (Object.keys(DEFAULT_FILTERS) as (keyof CallFilters)[]).forEach((k) => {
    if (f[k] !== DEFAULT_FILTERS[k] && f[k] !== "") sp.set(k, String(f[k]));
  });
  return sp.toString();
}

const SEV_RANK: Record<Severity, number> = { critical: 4, high: 3, medium: 2, low: 1 };
const STATUS_RANK: Record<CallStatus, number> = { violation: 4, needs_review: 3, error: 2, passed: 1 };

export function applyFilters(calls: Call[], f: CallFilters): Call[] {
  const now = new Date(NOW_ISO).getTime();
  const q = f.q.trim().toLowerCase();
  const rows = calls.filter((c) => {
    if (f.agent && c.agentId !== f.agent) return false;
    if (f.status && c.status !== f.status) return false;
    if (f.severity && c.highestSeverity !== f.severity) return false;
    if (f.range !== "all") {
      const ms = f.range === "24h" ? 86_400_000 : 7 * 86_400_000;
      if (new Date(c.startedAt).getTime() < now - ms) return false;
    }
    if (f.category && !getFindings(c.id).some((x) => POLICY_BY_ID[x.policyId].category === f.category)) return false;
    if (q && !(c.id.toLowerCase().includes(q) || transcriptContains(c.id, q))) return false;
    return true;
  });
  const dir = f.dir === "asc" ? 1 : -1;
  rows.sort((a, b) => {
    let d = 0;
    switch (f.sort) {
      case "highestSeverity":
        d = (a.highestSeverity ? SEV_RANK[a.highestSeverity] : 0) - (b.highestSeverity ? SEV_RANK[b.highestSeverity] : 0);
        break;
      case "status":
        d = STATUS_RANK[a.status] - STATUS_RANK[b.status];
        break;
      case "durationSec":
      case "findingsCount":
        d = a[f.sort] - b[f.sort];
        break;
      default:
        d = String(a[f.sort]).localeCompare(String(b[f.sort]));
    }
    return d * dir || b.startedAt.localeCompare(a.startedAt);
  });
  return rows;
}

export const allCalls = () => CALLS;

export function callsToCsv(rows: Call[]): string {
  const head = ["call_id", "started_at", "agent", "duration_sec", "channel", "status", "findings", "highest_severity", "run_id"];
  const esc = (v: string | number | null) => `"${String(v ?? "").replaceAll('"', '""')}"`;
  return [
    head.join(","),
    ...rows.map((c) =>
      [c.id, c.startedAt, c.agentId, c.durationSec, c.channel, c.status, c.findingsCount, c.highestSeverity, c.runId].map(esc).join(","),
    ),
  ].join("\n");
}
