"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Download, SearchX } from "lucide-react";
import type { ColumnDef } from "@tanstack/react-table";
import type { Call } from "@/lib/types";
import { useDemo } from "@/components/DemoState";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { FilterChip, Select, SearchInput } from "@/components/ui/fields";
import { SeverityBadge, StatusBadge } from "@/components/ui/badges";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { listCalls } from "@/lib/api";
import { DEFAULT_FILTERS, callsToCsv, parseFilters, serializeFilters, type CallFilters, type SortKey } from "@/lib/calls-filter";
import { AGENTS, agentLabel } from "@/lib/mock-data/calls";
import { POLICY_CATEGORIES } from "@/lib/mock-data/policies";
import { useAsync } from "@/lib/useAsync";
import { downloadTextFile, formatDateTime, formatDuration } from "@/lib/utils";

const STATUS_OPTS = [
  { value: "passed", label: "Passed" },
  { value: "violation", label: "Violation" },
  { value: "needs_review", label: "Needs review" },
  { value: "error", label: "Error" },
];
const SEV_OPTS = [
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];
const RANGE_OPTS = [
  { value: "all", label: "All (14 days)" },
  { value: "7d", label: "Last 7 days" },
  { value: "24h", label: "Last 24 hours" },
];

const CHANNEL_LABEL = { inbound: "Inbound", outbound: "Outbound", web: "Web" } as const;

export function CallsExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const { reviewed, toast } = useDemo();
  const filters = React.useMemo(() => parseFilters(sp), [sp]);

  const update = React.useCallback(
    (patch: Partial<CallFilters>, resetPage = true) => {
      const next = { ...filters, ...patch, ...(resetPage && !("page" in patch) ? { page: 1 } : {}) };
      const qs = serializeFilters(next);
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [filters, pathname, router],
  );

  // Debounced search box → URL
  const [q, setQ] = React.useState(filters.q);
  React.useEffect(() => setQ(filters.q), [filters.q]);
  React.useEffect(() => {
    if (q === filters.q) return;
    const t = window.setTimeout(() => update({ q }), 250);
    return () => window.clearTimeout(t);
  }, [q, filters.q, update]);

  const filterKey = serializeFilters(filters);
  const { data, isLoading, error, reload } = useAsync(() => listCalls(filters), [filterKey]);

  const columns = React.useMemo<ColumnDef<Call, unknown>[]>(
    () => [
      {
        id: "id",
        accessorFn: (c) => c.id,
        header: "Call ID",
        cell: ({ row }) => (
          <Link href={`/calls/${row.original.id}`} className="font-mono text-xs font-medium text-accent-strong hover:underline" onClick={(e) => e.stopPropagation()}>
            {row.original.id}
          </Link>
        ),
      },
      { id: "startedAt", accessorFn: (c) => c.startedAt, header: "Started at", cell: ({ row }) => <span className="tnum whitespace-nowrap">{formatDateTime(row.original.startedAt)}</span> },
      { id: "agentId", accessorFn: (c) => c.agentId, header: "Agent", cell: ({ row }) => agentLabel(row.original.agentId) },
      { id: "durationSec", accessorFn: (c) => c.durationSec, header: "Duration", cell: ({ row }) => <span className="tnum">{formatDuration(row.original.durationSec)}</span> },
      { id: "channel", accessorFn: (c) => c.channel, header: "Channel", cell: ({ row }) => CHANNEL_LABEL[row.original.channel] },
      {
        id: "status",
        accessorFn: (c) => c.status,
        header: "Status",
        cell: ({ row }) => (
          <span className="inline-flex items-center gap-1.5">
            <StatusBadge status={row.original.status} />
            {reviewed.has(row.original.id) ? <span className="text-[11px] font-medium text-ink-3">· reviewed</span> : null}
          </span>
        ),
      },
      { id: "findingsCount", accessorFn: (c) => c.findingsCount, header: "Findings", meta: { align: "right" }, cell: ({ row }) => <span className="tnum">{row.original.findingsCount}</span> },
      { id: "highestSeverity", accessorFn: (c) => c.highestSeverity, header: "Severity", cell: ({ row }) => <SeverityBadge severity={row.original.highestSeverity} /> },
    ],
    [reviewed],
  );

  const chips: { key: string; label: string; clear: Partial<CallFilters> }[] = [];
  if (filters.q) chips.push({ key: "q", label: `Search: “${filters.q}”`, clear: { q: "" } });
  if (filters.range !== "all") chips.push({ key: "range", label: RANGE_OPTS.find((o) => o.value === filters.range)!.label, clear: { range: "all" } });
  if (filters.agent) chips.push({ key: "agent", label: `Agent: ${agentLabel(filters.agent)}`, clear: { agent: "" } });
  if (filters.status) chips.push({ key: "status", label: `Status: ${STATUS_OPTS.find((o) => o.value === filters.status)?.label}`, clear: { status: "" } });
  if (filters.severity) chips.push({ key: "severity", label: `Severity: ${SEV_OPTS.find((o) => o.value === filters.severity)?.label}`, clear: { severity: "" } });
  if (filters.category) chips.push({ key: "category", label: `Category: ${filters.category}`, clear: { category: "" } });

  const clearAll = () => update({ ...DEFAULT_FILTERS, sort: filters.sort, dir: filters.dir, size: filters.size });

  const exportCsv = () => {
    if (!data) return;
    downloadTextFile("voiceguard-calls-demo.csv", callsToCsv(data.all), "text/csv");
    toast(`Exported ${data.all.length} calls to CSV (client-side, demo data).`, "success");
  };

  return (
    <>
      <PageHeader
        title="Calls"
        description="Find and triage audited calls · demo data"
        actions={
          <Button onClick={exportCsv} disabled={!data || data.total === 0}>
            <Download className="size-4" aria-hidden />
            Export CSV
          </Button>
        }
      />
      <Card>
        <div className="space-y-3 border-b border-line p-3">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-6">
            <SearchInput label="Search by call ID or transcript text" placeholder="Call ID or transcript text…" value={q} onChange={setQ} className="sm:col-span-2" />
            <Select label="Date range" value={filters.range} onChange={(v) => update({ range: v as CallFilters["range"] })} options={RANGE_OPTS} />
            <Select label="Agent" value={filters.agent} onChange={(v) => update({ agent: v })} placeholder="All agents" options={AGENTS.map((a) => ({ value: a.id, label: a.label }))} />
            <Select label="Status" value={filters.status} onChange={(v) => update({ status: v as CallFilters["status"] })} placeholder="Any status" options={STATUS_OPTS} />
            <Select label="Severity" value={filters.severity} onChange={(v) => update({ severity: v as CallFilters["severity"] })} placeholder="Any severity" options={SEV_OPTS} />
            <Select label="Policy category" value={filters.category} onChange={(v) => update({ category: v })} placeholder="Any category" options={POLICY_CATEGORIES.map((c) => ({ value: c, label: c }))} className="sm:col-span-2 lg:col-span-2" />
          </div>
          {chips.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2" aria-label="Active filters">
              {chips.map((c) => (
                <FilterChip key={c.key} label={c.label} onRemove={() => update(c.clear)} />
              ))}
              <button type="button" onClick={clearAll} className="text-xs font-medium text-ink-3 underline-offset-2 hover:text-ink hover:underline">
                Clear all
              </button>
            </div>
          ) : null}
        </div>

        {error ? (
          <ErrorState title="Couldn't load calls" description={error.message} onRetry={reload} />
        ) : (
          <DataTable
            caption="Calls"
            columns={columns}
            data={data?.rows ?? []}
            getRowId={(c) => c.id}
            rowLabel={(c) => `Open call ${c.id}`}
            onRowClick={(c) => router.push(`/calls/${c.id}`)}
            isLoading={isLoading && !data}
            minWidth={900}
            controlled={{
              sort: { id: filters.sort, desc: filters.dir === "desc" },
              onSortChange: (s) => update({ sort: s.id as SortKey, dir: s.desc ? "desc" : "asc" }, false),
              page: filters.page,
              pageSize: filters.size,
              total: data?.total ?? 0,
              onPageChange: (p) => update({ page: p }, false),
              onPageSizeChange: (n) => update({ size: n }),
            }}
            empty={
              <EmptyState
                icon={<SearchX className="size-5" aria-hidden />}
                title="No calls match these filters"
                description="Try widening the date range or removing a filter."
                action={chips.length ? <Button onClick={clearAll}>Clear all filters</Button> : undefined}
              />
            }
          />
        )}
      </Card>
    </>
  );
}
