"use client";

import * as React from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { Lock, Plus, Sparkles } from "lucide-react";
import type { Policy } from "@/lib/types";
import { useDemo } from "@/components/DemoState";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Modal } from "@/components/ui/Modal";
import { ModePill, Pill, SeverityBadge } from "@/components/ui/badges";
import { FilterChip, Select, SearchInput, Switch } from "@/components/ui/fields";
import { EmptyState } from "@/components/ui/states";
import { PolicyDetail } from "./PolicyDetail";
import { PolicyForm } from "./PolicyForm";
import type { PolicyFormOutput, PolicyFormValues } from "@/lib/policy-schema";
import { formatDate } from "@/lib/utils";
import { NOW_ISO } from "@/lib/mock-data/policies";

function nextVersion(v: string) {
  return `v${Number(v.replace("v", "")) + 1}`;
}

export function PoliciesView() {
  const { policies, upsertPolicy, togglePolicy, toast } = useDemo();
  const [q, setQ] = React.useState("");
  const [mode, setMode] = React.useState("");
  const [detailId, setDetailId] = React.useState<string | null>(null);
  const [editing, setEditing] = React.useState<Policy | "new" | null>(null);
  const [confirmDisable, setConfirmDisable] = React.useState<Policy | null>(null);

  const rows = React.useMemo(
    () => policies.filter((p) => (!mode || p.mode === mode) && (!q || `${p.id} ${p.name} ${p.category}`.toLowerCase().includes(q.toLowerCase()))),
    [policies, mode, q],
  );
  const detail = policies.find((p) => p.id === detailId) ?? null;

  const columns = React.useMemo<ColumnDef<Policy, unknown>[]>(
    () => [
      { id: "id", accessorKey: "id", header: "Policy ID", cell: ({ row }) => <span className="font-mono text-xs font-medium text-accent-strong">{row.original.id}</span> },
      {
        id: "name",
        accessorKey: "name",
        header: "Name",
        cell: ({ row }) => (
          <span className="font-medium text-ink">
            {row.original.name}
            {row.original.localDraft ? <span className="ml-2 align-middle"><Pill tone="warn">Local draft · not persisted</Pill></span> : null}
          </span>
        ),
      },
      { id: "category", accessorKey: "category", header: "Category" },
      { id: "mode", accessorKey: "mode", header: "Enforcement", cell: ({ row }) => <ModePill mode={row.original.mode} /> },
      {
        id: "severity",
        accessorFn: (p) => ({ critical: 4, high: 3, medium: 2, low: 1 })[p.severity],
        header: "Severity",
        cell: ({ row }) => <SeverityBadge severity={row.original.severity} />,
      },
      { id: "version", accessorKey: "version", header: "Version", cell: ({ row }) => <span className="font-mono text-xs">{row.original.version}</span> },
      {
        id: "enabled",
        accessorKey: "enabled",
        header: "Enabled",
        cell: ({ row }) => (
          <span onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()} className="inline-flex items-center gap-2">
            <Switch
              checked={row.original.enabled}
              label={`${row.original.enabled ? "Disable" : "Enable"} ${row.original.name}`}
              onChange={(v) => {
                if (!v && row.original.mode === "hard_invariant") setConfirmDisable(row.original);
                else {
                  togglePolicy(row.original.id, v);
                  toast(`${row.original.name} ${v ? "enabled" : "disabled"} locally — not persisted, backend not connected.`);
                }
              }}
            />
            <span className="text-xs text-ink-3">{row.original.enabled ? "On" : "Off"}</span>
          </span>
        ),
      },
      { id: "updatedAt", accessorKey: "updatedAt", header: "Last updated", cell: ({ row }) => <span className="tnum whitespace-nowrap">{formatDate(row.original.updatedAt)}</span> },
    ],
    [toast, togglePolicy],
  );

  const save = (values: PolicyFormValues) => {
    const v = values as PolicyFormOutput;
    const existing = editing && editing !== "new" ? editing : null;
    const version = existing ? nextVersion(existing.version) : "v1";
    const id = existing?.id ?? `POL-${String(policies.length + 1).padStart(3, "0")}`;
    const now = NOW_ISO;
    const policy: Policy = {
      id,
      name: v.name,
      category: v.category,
      mode: v.mode,
      severity: v.severity,
      version,
      enabled: v.enabled,
      updatedAt: now,
      description: v.description,
      rationale: v.rationale,
      channels: existing?.channels ?? ["inbound", "outbound", "web"],
      scopeNote: v.scopeNote,
      rule: v.mode === "hard_invariant" ? { kind: "deterministic", ruleId: v.ruleId, expression: v.expression } : { kind: "semantic", promptVersion: v.promptVersion, reviewThreshold: v.reviewThreshold },
      requiredEvidence: v.requiredEvidence.split("\n").map((l) => l.trim()).filter(Boolean),
      failClosed: v.failClosed,
      history: [...(existing?.history ?? []), { version, effectiveFrom: now, author: "s.desai@northwind.example", summary: existing ? "Edited locally (not persisted)." : "Created locally (not persisted)." }],
      localDraft: true,
    };
    upsertPolicy(policy);
    setEditing(null);
    setDetailId(id);
    toast(`${policy.name} saved as ${version} locally. Not persisted — backend not connected; nothing was deployed.`);
  };

  const editMode = editing && editing !== "new";

  return (
    <>
      <PageHeader
        title="Policies"
        description="Versioned safety and compliance policies · edits are local only"
        actions={
          <Button variant="primary" onClick={() => setEditing("new")}>
            <Plus className="size-4" aria-hidden /> New policy
          </Button>
        }
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-accent-line bg-accent-soft/60 px-3.5 py-2.5 text-[13px] text-ink-2">
          <p className="flex items-center gap-1.5 font-semibold text-accent-strong"><Lock className="size-3.5" aria-hidden /> Hard invariants</p>
          Deterministic checks. Cannot be downgraded by model output. Inability to evaluate is recorded as an error, never a pass.
        </div>
        <div className="rounded-lg border border-line bg-surface px-3.5 py-2.5 text-[13px] text-ink-2">
          <p className="flex items-center gap-1.5 font-semibold text-ink"><Sparkles className="size-3.5" aria-hidden /> Semantic review</p>
          Model-assisted. Can produce needs_review and must cite evidence. A timeout or invalid response is never a pass.
        </div>
      </div>
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <SearchInput label="Search policies" placeholder="Search ID, name or category…" value={q} onChange={setQ} className="w-full sm:w-72" />
          <Select label="Enforcement mode" value={mode} onChange={setMode} placeholder="All enforcement modes" className="w-full sm:w-56" options={[{ value: "hard_invariant", label: "Hard invariant" }, { value: "semantic_review", label: "Semantic review" }]} />
          {mode ? <FilterChip label={mode === "hard_invariant" ? "Hard invariant" : "Semantic review"} onRemove={() => setMode("")} /> : null}
        </div>
        <DataTable
          caption="Policies"
          columns={columns}
          data={rows}
          getRowId={(p) => p.id}
          rowLabel={(p) => `Open policy ${p.name}`}
          onRowClick={(p) => setDetailId(p.id)}
          selectedId={detailId}
          pageSize={10}
          minWidth={980}
          empty={<EmptyState title="No policies match" description="Adjust the search or enforcement filter." action={<Button onClick={() => { setQ(""); setMode(""); }}>Clear filters</Button>} />}
        />
      </Card>

      <Modal
        open={!!detail && !editing}
        onClose={() => setDetailId(null)}
        variant="drawer"
        title={detail?.name ?? ""}
        description={detail ? `${detail.id} · ${detail.version}` : undefined}
        footer={
          detail ? (
            <>
              <Button onClick={() => setDetailId(null)}>Close</Button>
              <Button variant="primary" onClick={() => setEditing(detail)}>
                Edit policy
              </Button>
            </>
          ) : undefined
        }
      >
        {detail ? <PolicyDetail policy={detail} /> : null}
      </Modal>

      <Modal
        open={!!editing}
        onClose={() => setEditing(null)}
        variant="drawer"
        title={editMode ? `Edit ${(editing as Policy).name}` : "New policy"}
        description={editMode ? `Saving creates ${nextVersion((editing as Policy).version)} locally.` : "Define a new policy. It will not be deployed."}
        footer={
          <>
            <Button onClick={() => setEditing(null)}>Cancel</Button>
            <Button variant="primary" type="submit" form="policy-form">
              Save locally
            </Button>
          </>
        }
      >
        {editing ? <PolicyForm key={editMode ? (editing as Policy).id : "new"} formId="policy-form" initial={editMode ? (editing as Policy) : undefined} onSubmit={save} /> : null}
      </Modal>

      <Modal
        open={!!confirmDisable}
        onClose={() => setConfirmDisable(null)}
        title="Disable a hard invariant?"
        description={confirmDisable ? `${confirmDisable.name} (${confirmDisable.id})` : undefined}
        footer={
          <>
            <Button onClick={() => setConfirmDisable(null)} data-autofocus>
              Keep enabled
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                if (confirmDisable) {
                  togglePolicy(confirmDisable.id, false);
                  toast(`${confirmDisable.name} disabled locally — not persisted, backend not connected.`);
                }
                setConfirmDisable(null);
              }}
            >
              Disable locally
            </Button>
          </>
        }
      >
        <p className="text-sm text-ink-2">
          Hard invariants guard against critical safety and compliance failures. Disabling it here only affects this browser session; in production this action would require elevated permissions and be written to the audit log.
        </p>
      </Modal>
    </>
  );
}
