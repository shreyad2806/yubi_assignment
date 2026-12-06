"use client";
import * as React from "react";
import Link from "next/link";
import { voiceguardApi, type ApiCallSummary } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { PageHeader } from "@/components/shell/PageHeader";
import { ArrowRight, FlaskConical, PlayCircle } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { ErrorState, EmptyState, Skeleton } from "@/components/ui/states";

export function CallsExplorer() {
 const [search,setSearch]=React.useState(""); const [status,setStatus]=React.useState("");
 const {data,error,reload}=useAsync(()=>voiceguardApi.calls({limit:100,offset:0,search:search||undefined,status:status||undefined}),[search,status]);
 const rows = data?.items ?? [];\n const evaluated = rows.filter((call) => call.status === "evaluated").length;\n const failed = rows.filter((call) => call.status === "failed").length;\n const processing = rows.filter((call) => !["evaluated", "failed"].includes(call.status)).length;\n return <><PageHeader title="Calls" description="Inspect ingested conversations, transcripts, and linked safety findings." actions={<><Link href="/try-voiceguard" className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong bg-surface px-3 text-sm font-medium text-ink-2 hover:bg-subtle"><PlayCircle className="size-4"/>Run sample</Link><Link href="/evaluations" className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-white hover:bg-accent-strong">Evaluations<ArrowRight className="size-4"/></Link></>}/>
 <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
 <Summary label="Calls in this view" value={rows.length}/>
 <Summary label="Evaluated" value={evaluated}/>
 <Summary label="In progress" value={processing}/>
 <Summary label="Failed" value={failed}/>
 </div>
 <Card><div className="flex flex-wrap gap-2 border-b border-line p-3">
 <label className="text-xs text-ink-3">Search calls<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Call or external ID" className="mt-1 block rounded-md border border-line bg-surface px-3 py-2 text-sm"/></label>
 <label className="text-xs text-ink-3">Status<select value={status} onChange={e=>setStatus(e.target.value)} className="mt-1 block rounded-md border border-line bg-surface px-3 py-2 text-sm"><option value="">All statuses</option>{["ingested","queued","processing","completed","failed"].map(x=><option key={x}>{x}</option>)}</select></label>
 </div>
 {error?<ErrorState title="Couldn't load calls" description={error.message} onRetry={reload}/>:!data?<div className="p-4"><Skeleton className="h-56"/></div>:data.items.length===0?<EmptyState title="No calls found" description="Ingest a call into this workspace to see it here."/>:
 <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead><tr className="border-b border-line text-xs text-ink-3"><th className="p-3">Call ID</th><th className="p-3">Agent</th><th className="p-3">Started</th><th className="p-3">Direction</th><th className="p-3">Duration</th><th className="p-3">Status</th></tr></thead><tbody>{data.items.map((c:ApiCallSummary)=><tr key={c.id} className="border-b border-line"><td className="p-3 font-mono text-xs"><Link className="text-accent-strong hover:underline" href={`/calls/${c.id}`}>{c.id}</Link></td><td className="p-3 font-mono text-xs">{c.agent_id}</td><td className="p-3">{new Date(c.started_at).toLocaleString()}</td><td className="p-3">{c.direction}</td><td className="p-3">{c.duration_seconds ?? "—"}</td><td className="p-3">{c.status}</td></tr>)}</tbody></table></div>}
 <p className="border-t border-line p-3 text-xs text-ink-3">{data ? `Showing ${data.items.length} of ${data.pagination.total} calls` : "Workspace-scoped results"}</p>
 </Card></>;
}

function Summary({label,value}:{label:string;value:number}) { return <div className="rounded-lg border border-line bg-surface p-3"><p className="text-xs text-ink-3">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums">{value}</p></div> }
