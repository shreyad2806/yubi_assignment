"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import type { AuditEvent } from "@/lib/types";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/shell/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Modal } from "@/components/ui/Modal";
import { Pill } from "@/components/ui/badges";
import { Select, inputCls } from "@/components/ui/fields";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { listAuditEvents } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { formatDateTime } from "@/lib/utils";

const RESULT_TONE = { success: "ok", failure: "crit", denied: "warn" } as const;

function entityHref(e: AuditEvent["entity"]) {
  if (e.type === "call") return `/calls/${e.id}`;
  if (e.type === "run") return `/evaluations?run=${e.id}`;
  if (e.type === "policy") return "/policies";
  return null;
}

function JsonBlock({ title, value }: { title: string; value: Record<string, unknown> | null }) {
  return (
    <div className="min-w-0">
      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">{title}</h4>
      {value ? (
        <pre className="scroll-thin overflow-x-auto rounded-md bg-navy-900 p-3 font-mono text-xs leading-relaxed text-navy-ink">{JSON.stringify(value, null, 2)}</pre>
      ) : (
        <p className="rounded-md border border-dashed border-line-strong px-3 py-3 text-xs text-ink-3">Not applicable</p>
      )}
    </div>
  );
}

export function AuditEventDetails({ event }: { event: AuditEvent }) {
  const href = entityHref(event.entity);
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
        <div><dt className="text-xs text-ink-3">Timestamp</dt><dd className="tnum mt-0.5">{formatDateTime(event.timestamp)}</dd></div>
        <div><dt className="text-xs text-ink-3">Result</dt><dd className="mt-0.5"><Pill tone={RESULT_TONE[event.result]}>{event.result}</Pill></dd></div>
        <div><dt className="text-xs text-ink-3">Actor</dt><dd className="mt-0.5">{event.actor.name} <span className="text-xs text-ink-3">({event.actor.kind})</span></dd></div>
        <div><dt className="text-xs text-ink-3">Event</dt><dd className="mt-0.5 font-mono text-xs">{event.event}</dd></div>
        <div><dt className="text-xs text-ink-3">Entity</dt><dd className="mt-0.5">{event.entity.type} · {href ? <Link href={href} className="font-mono text-xs text-accent-strong hover:underline">{event.entity.id}</Link> : <span className="font-mono text-xs">{event.entity.id}</span>}</dd></div>
        <div><dt className="text-xs text-ink-3">Policy / evaluator version</dt><dd className="mt-0.5 font-mono text-xs">{event.policyVersion ?? "—"}{event.evaluatorVersion ? ` · ${event.evaluatorVersion}` : ""}</dd></div>
        <div><dt className="text-xs text-ink-3">Correlation ID</dt><dd className="mt-0.5 font-mono text-xs">{event.correlationId}</dd></div>
        <div><dt className="text-xs text-ink-3">Immutable record ID</dt><dd className="mt-0.5 break-all font-mono text-xs">{event.id}</dd></div>
      </dl>
      {event.note ? <p className="rounded-md bg-subtle px-3 py-2 text-[13px] text-ink-2">{event.note}</p> : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <JsonBlock title="Before" value={event.before} />
        <JsonBlock title="After" value={event.after} />
      </div>
      <p className="text-xs text-ink-3">Records are append-only. Values are shown only where safe; secrets and raw customer data are never stored in audit events.</p>
    </div>
  );
}

export function AuditView() {
  const router = useRouter();
  const sp = useSearchParams();
  const { data, isLoading, error, reload } = useAsync(listAuditEvents, []);
  const [actor, setActor] = React.useState("");
  const [eventType, setEventType] = React.useState("");
  const [entity, setEntity] = React.useState("");
  const [from, setFrom] = React.useState("");
  const [to, setTo] = React.useState("");
  const selectedId = sp.get("event");

  const actors = React.useMemo(() => Array.from(new Set((data ?? []).map((e) => e.actor.name))).sort(), [data]);
  const types = React.useMemo(() => Array.from(new Set((data ?? []).map((e) => e.event))).sort(), [data]);

  const rows = React.useMemo(
    () =>
      (data ?? []).filter((e) => {
        if (actor && e.actor.name !== actor) return false;
        if (eventType && e.event !== eventType) return false;
        if (entity && e.entity.type !== entity) return false;
        const day = e.timestamp.slice(0, 10);
        if (from && day < from) return false;
        if (to && day > to) return false;
        return true;
      }),
    [data, actor, eventType, entity, from, to],
  );
  const selected = data?.find((e) => e.id === selectedId) ?? null;
  const hasFilters = !!(actor || eventType || entity || from || to);
  const setSel = (id: string | null) => router.replace(id ? `/audit?event=${id}` : "/audit", { scroll: false });

  const columns = React.useMemo<ColumnDef<AuditEvent, unknown>[]>(
    () => [
      { id: "timestamp", accessorKey: "timestamp", header: "Timestamp", cell: ({ row }) => <span className="tnum whitespace-nowrap">{formatDateTime(row.original.timestamp)}</span> },
      { id: "actor", accessorFn: (e) => e.actor.name, header: "Actor / service", cell: ({ row }) => <span>{row.original.actor.name}{row.original.actor.kind === "service" ? <span className="ml-1.5 text-xs text-ink-3">service</span> : null}</span> },
      { id: "event", accessorKey: "event", header: "Event", cell: ({ row }) => <span className="font-mono text-xs">{row.original.event}</span> },
      { id: "entity", accessorFn: (e) => `${e.entity.type}:${e.entity.id}`, header: "Entity", cell: ({ row }) => <span className="font-mono text-xs">{row.original.entity.id}</span> },
      { id: "version", accessorFn: (e) => e.policyVersion ?? "", header: "Policy / evaluator version", cell: ({ row }) => <span className="font-mono text-xs">{row.original.policyVersion ?? "—"}</span> },
      { id: "corr", accessorKey: "correlationId", header: "Correlation ID", cell: ({ row }) => <span className="font-mono text-xs text-ink-3">{row.original.correlationId}</span> },
      { id: "result", accessorKey: "result", header: "Result", cell: ({ row }) => <Pill tone={RESULT_TONE[row.original.result]}>{row.original.result}</Pill> },
    ],
    [],
  );

  return (
    <>
      <PageHeader title="Audit Log" description="Append-only record of sensitive operations and evaluation decisions · demo data" />
      <Card>
        <div className="grid gap-2 border-b border-line p-3 sm:grid-cols-2 lg:grid-cols-5">
          <Select label="Actor" value={actor} onChange={setActor} placeholder="Any actor" options={actors.map((a) => ({ value: a, label: a }))} />
          <Select label="Event type" value={eventType} onChange={setEventType} placeholder="Any event" options={types.map((t) => ({ value: t, label: t }))} />
          <Select label="Entity" value={entity} onChange={setEntity} placeholder="Any entity" options={["run", "policy", "call", "report", "workspace"].map((t) => ({ value: t, label: t }))} />
          <input type="date" aria-label="From date" value={from} onChange={(e) => setFrom(e.target.value)} className={inputCls} />
          <input type="date" aria-label="To date" value={to} onChange={(e) => setTo(e.target.value)} className={inputCls} />
          {hasFilters ? (
            <div className="sm:col-span-2 lg:col-span-5">
              <Button size="sm" variant="ghost" onClick={() => { setActor(""); setEventType(""); setEntity(""); setFrom(""); setTo(""); }}>
                Clear all filters
              </Button>
            </div>
          ) : null}
        </div>
        {error ? (
          <ErrorState title="Couldn't load audit log" description={error.message} onRetry={reload} />
        ) : (
          <DataTable
            caption="Audit events"
            columns={columns}
            data={rows}
            getRowId={(e) => e.id}
            rowLabel={(e) => `Open audit event ${e.event} on ${e.entity.id}`}
            onRowClick={(e) => setSel(e.id)}
            selectedId={selectedId}
            isLoading={isLoading && !data}
            pageSize={12}
            minWidth={1000}
            empty={<EmptyState title="No audit events match" description="Adjust or clear the filters." />}
          />
        )}
      </Card>
      <Modal open={!!selectedId && !isLoading} onClose={() => setSel(null)} variant="drawer" title={selected ? selected.event : "Event not found"} description={selected ? `${selected.entity.type} ${selected.entity.id}` : undefined}>
        {selected ? <AuditEventDetails event={selected} /> : <EmptyState title="Event not found" />}
      </Modal>
    </>
  );
}
