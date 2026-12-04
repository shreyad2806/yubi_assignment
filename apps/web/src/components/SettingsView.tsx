"use client";

import * as React from "react";
import { CircleCheck, CircleOff, ShieldCheck } from "lucide-react";
import { useDemo } from "@/components/DemoState";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { Pill } from "@/components/ui/badges";
import { Button } from "@/components/ui/Button";
import { Field, inputCls } from "@/components/ui/fields";
import { cn } from "@/lib/utils";

const SECTIONS = [
  { id: "workspace", label: "Workspace & environment" },
  { id: "providers", label: "Evaluator providers" },
  { id: "retention", label: "Retention & redaction" },
  { id: "team", label: "Team & permissions" },
  { id: "api", label: "API connection" },
];

const TEAM = [
  { name: "Shreya Desai", email: "s.desai@northwind.example", role: "Safety Admin" },
  { name: "Arjun Rao", email: "a.rao@northwind.example", role: "Policy Author" },
  { name: "Meera Iyer", email: "m.iyer@northwind.example", role: "Reviewer" },
  { name: "Read-only viewer", email: "viewer@northwind.example", role: "Viewer" },
];
const PERMS: { cap: string; roles: Record<string, boolean> }[] = [
  { cap: "View calls and findings", roles: { "Safety Admin": true, "Policy Author": true, Reviewer: true, Viewer: true } },
  { cap: "Mark calls reviewed", roles: { "Safety Admin": true, "Policy Author": false, Reviewer: true, Viewer: false } },
  { cap: "Edit semantic policies", roles: { "Safety Admin": true, "Policy Author": true, Reviewer: false, Viewer: false } },
  { cap: "Edit hard invariants", roles: { "Safety Admin": true, "Policy Author": false, Reviewer: false, Viewer: false } },
  { cap: "Run evaluations", roles: { "Safety Admin": true, "Policy Author": true, Reviewer: false, Viewer: false } },
];
const ROLES = ["Safety Admin", "Policy Author", "Reviewer", "Viewer"];

export function SettingsView() {
  const { env, toast } = useDemo();
  const [active, setActive] = React.useState("workspace");

  React.useEffect(() => {
    const els = SECTIONS.map((s) => document.getElementById(s.id)).filter(Boolean) as HTMLElement[];
    const io = new IntersectionObserver(
      (entries) => {
        const vis = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
        if (vis) setActive(vis.target.id);
      },
      { rootMargin: "-20% 0px -65% 0px" },
    );
    els.forEach((e) => io.observe(e));
    return () => io.disconnect();
  }, []);

  return (
    <>
      <PageHeader title="Settings" description="Workspace configuration · read-only in the demo" />
      <div className="grid gap-5 lg:grid-cols-[200px_minmax(0,1fr)]">
        <nav aria-label="Settings sections" className="lg:sticky lg:top-20 lg:self-start">
          <ul className="flex gap-1 overflow-x-auto lg:flex-col">
            {SECTIONS.map((s) => (
              <li key={s.id}>
                <a
                  href={`#${s.id}`}
                  aria-current={active === s.id ? "true" : undefined}
                  className={cn("block whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium", active === s.id ? "bg-accent-soft text-accent-strong" : "text-ink-3 hover:bg-subtle hover:text-ink")}
                >
                  {s.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="space-y-4">
          <Card id="workspace" className="scroll-mt-20">
            <CardHeader title="Workspace and environment" />
            <div className="grid gap-4 p-4 sm:grid-cols-2">
              <Field label="Workspace name" htmlFor="ws-name">
                <input id="ws-name" readOnly value="Northwind Bank — Voice Agents (demo)" className={inputCls} />
              </Field>
              <Field label="Environment" htmlFor="ws-env">
                <input id="ws-env" readOnly value={env === "demo" ? "Demo" : "Local (no API)"} className={inputCls} />
              </Field>
              <Field label="Tenant ID" htmlFor="ws-tenant">
                <input id="ws-tenant" readOnly value="tnt_demo_northwind" className={`${inputCls} font-mono text-[13px]`} />
              </Field>
              <Field label="Time zone for display" htmlFor="ws-tz">
                <input id="ws-tz" readOnly value="UTC" className={inputCls} />
              </Field>
            </div>
            <p className="border-t border-line px-4 py-2.5 text-xs text-ink-3">Editing is disabled until the backend is connected.</p>
          </Card>

          <Card id="providers" className="scroll-mt-20">
            <CardHeader title="Evaluator provider status" description="Mock status. No credentials are displayed or stored in the UI." />
            <ul className="divide-y divide-line">
              {[
                { name: "Deterministic rules engine", detail: "rules-engine 1.4.2 · runs in-process", state: "Operational (mock)", ok: true },
                { name: "Semantic evaluator (LLM adapter)", detail: "semantic-eval 0.9.1 · prompt p3.2", state: "Degraded (mock)", ok: false },
                { name: "Transcription normaliser", detail: "normalizer 2.0.0", state: "Operational (mock)", ok: true },
              ].map((p) => (
                <li key={p.name} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                  <div>
                    <p className="text-sm font-medium text-ink">{p.name}</p>
                    <p className="text-xs text-ink-3">{p.detail}</p>
                  </div>
                  <Pill tone={p.ok ? "ok" : "warn"}>{p.ok ? <CircleCheck className="size-3" aria-hidden /> : <CircleOff className="size-3" aria-hidden />}{p.state}</Pill>
                </li>
              ))}
            </ul>
            <p className="border-t border-line px-4 py-2.5 text-xs text-ink-3">Hard invariants never depend on the semantic provider; a provider outage yields evaluation_error for semantic policies, not a pass.</p>
          </Card>

          <Card id="retention" className="scroll-mt-20">
            <CardHeader title="Data retention and redaction" description="Read-only policy summary" />
            <dl className="grid gap-4 p-4 sm:grid-cols-2">
              <div><dt className="text-xs text-ink-3">Transcript retention</dt><dd className="mt-0.5 text-sm text-ink">90 days, then deleted</dd></div>
              <div><dt className="text-xs text-ink-3">Audit log retention</dt><dd className="mt-0.5 text-sm text-ink">7 years, append-only</dd></div>
              <div className="sm:col-span-2"><dt className="text-xs text-ink-3">Redaction</dt><dd className="mt-0.5 text-sm text-ink-2">Card numbers, government IDs, and dates of birth are redacted at ingestion before transcripts are stored. The demo uses only synthetic transcripts.</dd></div>
              <div className="sm:col-span-2"><dt className="text-xs text-ink-3">Tenant isolation</dt><dd className="mt-0.5 text-sm text-ink-2">Calls, policies and findings are scoped to a tenant boundary.</dd></div>
            </dl>
          </Card>

          <Card id="team" className="scroll-mt-20">
            <CardHeader title="Team roles and permissions" description="Read-only mock" />
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-[13px]">
                <caption className="sr-only">Team members</caption>
                <thead>
                  <tr className="border-b border-line text-xs uppercase tracking-wide text-ink-3">
                    <th scope="col" className="px-4 py-2 font-semibold">Member</th>
                    <th scope="col" className="px-4 py-2 font-semibold">Role</th>
                  </tr>
                </thead>
                <tbody>
                  {TEAM.map((m) => (
                    <tr key={m.email} className="border-b border-line last:border-0">
                      <td className="px-4 py-2.5"><span className="font-medium text-ink">{m.name}</span><br /><span className="text-xs text-ink-3">{m.email}</span></td>
                      <td className="px-4 py-2.5"><Pill>{m.role}</Pill></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="scroll-thin overflow-x-auto border-t border-line">
              <table className="w-full min-w-[560px] text-left text-[13px]">
                <caption className="sr-only">Role permissions matrix</caption>
                <thead>
                  <tr className="border-b border-line text-xs uppercase tracking-wide text-ink-3">
                    <th scope="col" className="px-4 py-2 font-semibold">Capability</th>
                    {ROLES.map((r) => <th key={r} scope="col" className="px-2 py-2 text-center font-semibold">{r}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {PERMS.map((p) => (
                    <tr key={p.cap} className="border-b border-line last:border-0">
                      <td className="px-4 py-2.5 text-ink-2">{p.cap}</td>
                      {ROLES.map((r) => (
                        <td key={r} className="px-2 py-2.5 text-center">
                          {p.roles[r] ? <><CircleCheck className="mx-auto size-4 text-ok" aria-hidden /><span className="sr-only">Allowed</span></> : <><span aria-hidden className="text-ink-3">—</span><span className="sr-only">Not allowed</span></>}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card id="api" className="scroll-mt-20">
            <CardHeader title="API connection status" />
            <div className="space-y-3 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-medium text-ink">VoiceGuard API</p>
                  <p className="font-mono text-xs text-ink-3">Base URL not configured</p>
                </div>
                <Pill tone="crit"><CircleOff className="size-3" aria-hidden /> Not connected</Pill>
              </div>
              <p className="flex items-start gap-2 rounded-md bg-subtle px-3 py-2 text-[13px] text-ink-2">
                <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
                The console is running on local demo fixtures. Requests go through typed service functions so real endpoints can be swapped in without changing the UI.
              </p>
              <Button onClick={() => toast("Connection test simulated — no API configured.")}>Test connection</Button>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
