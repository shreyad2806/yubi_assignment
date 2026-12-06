"use client";

import * as React from "react";
import Link from "next/link";
import { AlertCircle, ArrowRight, CheckCircle2, Clock3, Download, FileSpreadsheet, FlaskConical, Loader2, PhoneCall, Play } from "lucide-react";

type Agent = { id: string; name: string; status: string; external_agent_id?: string | null };
type ProgressItem = { call_id: string; status: string; evaluation_status: string; outcome: string | null; duration_seconds: number | null; evaluation_duration_ms?: number | null; attempts?: number; max_attempts?: number; last_error?: string | null };
type Dataset = { file: string; title: string; description: string; count: number; level: string };

const datasets: Dataset[] = [
  { file: "voiceguard-basic-safety.csv", title: "Basic safety", description: "Compliant conversations and direct policy violations.", count: 10, level: "Beginner" },
  { file: "voiceguard-adversarial.csv", title: "Adversarial scenarios", description: "Credential solicitation, disclosure gaps, and escalation cases.", count: 20, level: "Intermediate" },
  { file: "voiceguard-mixed-benchmark.csv", title: "Mixed benchmark", description: "A larger repeatable synthetic workload across safety scenarios.", count: 100, level: "Advanced" },
];

function apiConfig() {
  const root = process.env.NEXT_PUBLIC_API_BASE_URL?.trim().replace(/\/+$/, "");
  const workspace = process.env.NEXT_PUBLIC_WORKSPACE_ID?.trim();
  if (!root || !workspace) throw new Error("Configure NEXT_PUBLIC_API_BASE_URL and NEXT_PUBLIC_WORKSPACE_ID in apps/web/.env.local.");
  return { root: root.endsWith("/api/v1") ? root : root + "/api/v1", workspace };
}

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { root, workspace } = apiConfig();
  const response = await fetch(root + path, {
    ...init,
    headers: { Accept: "application/json", "X-Workspace-ID": workspace, ...(init.headers || {}) },
    cache: "no-store",
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `API request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export function TryVoiceGuardView() {
  const [agents, setAgents] = React.useState<Agent[]>([]);
  const [agentId, setAgentId] = React.useState("");
  const [file, setFile] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [message, setMessage] = React.useState("");
  const [items, setItems] = React.useState<ProgressItem[]>([]);
  const [loadingAgents, setLoadingAgents] = React.useState(true);

  React.useEffect(() => {
    let active = true;
    api<{ items: Agent[] }>("/agents?limit=100&status=active")
      .then((result) => { if (active) { setAgents(result.items); if (result.items[0]) setAgentId(result.items[0].id); } })
      .catch((err) => { if (active) setError(err instanceof Error ? err.message : "Unable to load agents."); })
      .finally(() => { if (active) setLoadingAgents(false); });
    return () => { active = false; };
  }, []);

  const callIds = items.map((item) => item.call_id);
  const callIdKey = callIds.join(",");
  React.useEffect(() => {
    if (!callIdKey) return;
    const ids = callIdKey.split(",");
    let active = true;
    const refresh = async () => {
      try {
        const params = new URLSearchParams();
        ids.forEach((id) => params.append("call_ids", id));
        const result = await api<{ items: ProgressItem[] }>(`/demo-imports/progress?${params.toString()}`);
        if (active) setItems(result.items);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Unable to refresh evaluation progress.");
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [callIdKey]);

  async function submit() {
    if (!file || !agentId) return;
    setBusy(true); setError(""); setMessage(""); setItems([]);
    try {
      const csv = await file.text();
      const result = await api<{ accepted: number; created_count: number; replayed_count: number; calls: { call_id: string; replayed?: boolean }[]; message: string }>(
        `/demo-imports?agent_id=${encodeURIComponent(agentId)}`,
        { method: "POST", headers: { "Content-Type": "text/csv; charset=utf-8" }, body: csv },
      );
      const uniqueCalls = Array.from(new Map(result.calls.map((call) => [call.call_id, call])).values());
      setItems(uniqueCalls.map((call) => ({ call_id: call.call_id, status: "ingested", evaluation_status: "queued", outcome: null, duration_seconds: null })));
      const parts: string[] = [];
      if (result.created_count) parts.push(`${result.created_count} new calls queued`);
      if (result.replayed_count) parts.push(`${result.replayed_count} existing calls reused (not duplicated)`);
      setMessage(parts.length ? parts.join(" · ") + "." : `${result.accepted} calls processed.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV import failed.");
    } finally {
      setBusy(false);
    }
  }

  const completed = items.filter((item) => ["completed", "partial", "failed"].includes(item.evaluation_status)).length;
  const queued = items.filter((item) => item.evaluation_status === "queued").length;
  const inProgress = items.filter((item) => item.evaluation_status === "running").length;
  const failed = items.filter((item) => item.evaluation_status === "failed").length;
  const passed = items.filter((item) => item.outcome === "pass").length;
  const violations = items.filter((item) => item.outcome === "violation").length;
  const review = items.filter((item) => item.outcome === "needs_review").length;
  const running = items.length > 0 && completed < items.length;

  return <div className="space-y-6">
    <div>
      <p className="text-sm font-medium text-accent">Evaluator quickstart · Step 2 of 4</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight">Try VoiceGuard</h1>
      <p className="mt-2 max-w-3xl text-sm text-ink-2">Upload a sample conversation dataset and follow it through ingestion, deterministic policy evaluation, and evidence review. Results are saved to your workspace and remain available for review.</p>
      <div className="mt-4 flex flex-wrap gap-2"><Link href="/" className="inline-flex h-9 items-center rounded-md border border-line-strong bg-surface px-3 text-sm font-medium text-ink-2 hover:bg-subtle">Overview</Link><Link href="/evaluations" className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong bg-surface px-3 text-sm font-medium text-ink-2 hover:bg-subtle"><FlaskConical className="size-4"/>Evaluations</Link></div>
    </div>

    <section className="grid gap-4 md:grid-cols-3">
      {datasets.map((dataset) => <article key={dataset.file} className="rounded-lg border border-line bg-surface p-4">
        <div className="flex items-center justify-between"><FileSpreadsheet className="size-5 text-accent"/><span className="rounded-full bg-subtle px-2 py-1 text-xs text-ink-2">{dataset.level}</span></div>
        <h2 className="mt-3 font-semibold">{dataset.title}</h2>
        <p className="mt-1 min-h-10 text-sm text-ink-2">{dataset.description}</p>
        <p className="mt-3 text-xs text-ink-3">{dataset.count} synthetic calls · CSV</p>
        <a className="mt-3 inline-flex items-center gap-2 text-sm font-medium text-accent hover:underline" href={`/samples/${dataset.file}`} download><Download className="size-4"/> Download CSV</a>
      </article>)}
    </section>

    <section className="rounded-lg border border-line bg-surface p-5">
      <h2 className="font-semibold">Run a sample dataset</h2>
      <p className="mt-1 text-sm text-ink-2">Choose an active agent from this workspace, then upload one of the CSV files above. The full file is validated before any calls are created.</p>
      <div className="mt-4 grid gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end">
        <label className="block text-sm font-medium">Workspace agent
          <select className="mt-1 h-10 w-full rounded-md border border-line-strong bg-canvas px-3 text-sm" value={agentId} onChange={(event) => setAgentId(event.target.value)} disabled={loadingAgents || !agents.length}>
            {agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
          </select>
        </label>
        <label className="block text-sm font-medium">CSV file
          <input className="mt-1 block h-10 w-full rounded-md border border-line-strong bg-canvas px-2 py-1.5 text-sm" type="file" accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] || null)}/>
        </label>
        <button onClick={submit} disabled={busy || !file || !agentId} className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-white hover:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-50">{busy ? <Loader2 className="size-4 animate-spin"/> : <Play className="size-4"/>} {busy ? "Importing…" : "Run evaluation"}</button>
      </div>
      {!loadingAgents && !agents.length && <p className="mt-3 text-sm text-crit">No active agents found in this workspace. Create an agent before importing calls.</p>}
      <p className="mt-3 text-xs text-ink-3">Limits: 5 MiB and 100 calls per upload. Synthetic data only. Duplicate external call IDs are idempotent; changed payloads conflict.</p>
      <p className="mt-3 text-xs text-ink-3">Evaluations run automatically. Results and supporting evidence appear here as processing completes.</p>
      {message && <p role="status" className="mt-4 flex items-center gap-2 text-sm text-ok"><CheckCircle2 className="size-4"/>{message}</p>}
      {error && <p role="alert" className="mt-4 flex items-center gap-2 text-sm text-crit"><AlertCircle className="size-4"/>{error}</p>}
    </section>

    {items.length > 0 && <section className="rounded-lg border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="font-semibold">Evaluation progress</h2><p className="mt-1 text-sm text-ink-2">{completed} of {items.length} calls have reached a terminal evaluation state.</p></div>{running && <span className="inline-flex items-center gap-2 text-xs text-ink-2"><Clock3 className="size-4"/>Live updates · every 2.5 seconds</span>}</div>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-subtle"><div className="h-full rounded-full bg-accent transition-all" style={{ width: `${(completed / items.length) * 100}%` }}/></div>
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Metric label="Processed" value={completed}/><Metric label="Passed" value={passed}/><Metric label="Violations" value={violations}/><Metric label="Needs review" value={review}/><Metric label="Pending" value={items.length - completed}/>
      </div>
      <div className="mt-5 max-h-80 overflow-auto rounded-md border border-line">
        <table className="w-full text-left text-sm"><thead className="sticky top-0 bg-subtle text-xs text-ink-2"><tr><th className="p-3">Call ID</th><th className="p-3">Worker status</th><th className="p-3">Outcome</th><th className="p-3">Call duration</th></tr></thead><tbody>{items.map((item) => <tr key={item.call_id} className="border-t border-line"><td className="p-3 font-mono text-xs"><Link className="text-accent-strong hover:underline" href={`/calls/${item.call_id}`}>{item.call_id.slice(0, 12)}…</Link></td><td className="p-3"><span className={item.evaluation_status === "failed" ? "font-medium text-crit" : item.evaluation_status === "running" ? "font-medium text-accent-strong" : item.evaluation_status === "queued" ? "text-warn" : "text-ok"}>{item.evaluation_status === "running" ? "Evaluating" : item.evaluation_status === "queued" ? "Waiting for worker" : item.evaluation_status}</span>{item.evaluation_status === "failed" && <p className="mt-1 max-w-xs whitespace-normal text-xs text-crit">{item.last_error || "No failure detail recorded."} {item.attempts != null ? `(${item.attempts}/${item.max_attempts} attempts)` : ""}</p>}</td><td className="p-3">{item.outcome || (item.evaluation_status === "failed" ? "evaluation_error" : "—")}</td><td className="p-3">{formatCallDuration(item.duration_seconds)}</td></tr>)}</tbody></table>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-canvas p-3"><div><p className="text-sm font-semibold">Continue your review</p><p className="mt-0.5 text-xs text-ink-3">Open persisted evaluation runs or inspect the imported conversations and their transcripts.</p></div><div className="flex flex-wrap gap-2"><Link href="/evaluations" className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong bg-surface px-3 text-sm font-medium hover:bg-subtle"><FlaskConical className="size-4"/>Evaluations</Link><Link href="/calls" className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-white hover:bg-accent-strong"><PhoneCall className="size-4"/>Calls<ArrowRight className="size-4"/></Link></div></div>
    </section>}
  </div>;
}

function formatCallDuration(seconds: number | null): string {
  if (seconds == null) return "—";
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = seconds % 60;
  return remainingSeconds ? `${minutes}m ${remainingSeconds}s` : `${minutes}m`;
}

function Metric({ label, value }: { label: string; value: number }) {
  return <div className="rounded-md bg-subtle p-3"><p className="text-xs text-ink-2">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums">{value}</p></div>;
}
