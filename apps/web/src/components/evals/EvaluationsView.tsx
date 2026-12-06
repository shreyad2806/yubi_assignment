"use client";
import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { voiceguardApi } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { PageHeader } from "@/components/shell/PageHeader";
import { ArrowRight, PhoneCall, PlayCircle } from "lucide-react";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, EmptyState, Skeleton } from "@/components/ui/states";

export function EvaluationsView() {
 const sp=useSearchParams(); const [status,setStatus]=React.useState("");
 const {data,error,reload}=useAsync(()=>voiceguardApi.evaluations({limit:100,offset:0,status:status||undefined}),[status]);
 const rows=data?.items ?? [];
 const passed=rows.filter(r=>r.overall_outcome==="pass").length;
 const violations=rows.filter(r=>r.overall_outcome==="violation").length;
 const needsReview=rows.filter(r=>r.overall_outcome==="needs_review").length;
 const avgDuration=rows.length?Math.round(rows.reduce((sum,r)=>sum+(r.duration_ms??0),0)/rows.length):0;
 const selectedId=sp.get("run");
 const detail=useAsync(()=>selectedId?voiceguardApi.evaluation(selectedId):Promise.resolve(null),[selectedId]);
 return <><PageHeader title="Evaluations" description="Track persisted runs, policy outcomes, and the evidence behind each decision." actions={<><Link href="/try-voiceguard" className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong bg-surface px-3 text-sm font-medium text-ink-2 hover:bg-subtle"><PlayCircle className="size-4"/>Run sample</Link><Link href="/calls" className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-white hover:bg-accent-strong"><PhoneCall className="size-4"/>Inspect calls<ArrowRight className="size-4"/></Link></>}/>
 <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
 <Summary label="Runs loaded" value={rows.length}/>
 <Summary label="Passed" value={passed}/>
 <Summary label="Violations" value={violations}/>
 <Summary label="Needs review" value={needsReview}/>
 <Summary label="Avg. evaluation time" value={avgDuration} suffix="ms"/>
 </div>
 <Card><div className="border-b border-line p-3"><label className="text-xs text-ink-3">Run status<select className="ml-2 rounded border border-line bg-surface px-2 py-1 text-sm" value={status} onChange={e=>setStatus(e.target.value)}><option value="">All</option>{["completed","failed","processing"].map(x=><option key={x}>{x}</option>)}</select></label></div>
 {error?<ErrorState title="Couldn't load evaluations" description={error.message} onRetry={reload}/>:!data?<div className="p-4"><Skeleton className="h-48"/></div>:!data.items.length?<EmptyState title="No evaluation runs"/>:
 <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead><tr className="border-b border-line text-xs text-ink-3"><th className="p-3">Run</th><th className="p-3">Call</th><th className="p-3">Call started</th><th className="p-3">Evaluated at</th><th className="p-3">Trigger</th><th className="p-3">Outcome</th><th className="p-3">Violations</th><th className="p-3">Needs review</th><th className="p-3">Duration</th></tr></thead><tbody>{data.items.map(r=><tr key={r.id} className="border-b border-line"><td className="p-3 font-mono text-xs"><Link href={`/evaluations?run=${r.id}`} className="text-accent-strong">{r.id}</Link></td><td className="p-3 font-mono text-xs"><Link href={`/calls/${r.call_id}`}>{r.call_id}</Link></td><td className="p-3 whitespace-nowrap">{formatTimestamp(r.call_started_at)}</td><td className="p-3 whitespace-nowrap">{formatTimestamp(r.completed_at ?? r.created_at)}</td><td className="p-3">{r.trigger_type}</td><td className="p-3"><Outcome value={r.overall_outcome}/></td><td className="p-3 tnum">{r.violation_count}</td><td className="p-3 tnum">{r.needs_review_count}</td><td className="p-3 tnum">{r.duration_ms} ms</td></tr>)}</tbody></table></div>}
 </Card>
 {selectedId?<Card className="mt-4"><CardHeader title={`Evaluation ${selectedId}`}/>{detail.error?<ErrorState title="Couldn't load evaluation detail" description={detail.error.message} onRetry={detail.reload}/>:detail.isLoading||!detail.data?<div className="p-4"><Skeleton className="h-32"/></div>:<pre className="overflow-x-auto p-4 text-xs">{JSON.stringify(detail.data,null,2)}</pre>}</Card>:null}
 </>;
}

function Summary({label,value,suffix}:{label:string;value:number;suffix?:string}) { return <div className="rounded-lg border border-line bg-surface p-3"><p className="text-xs text-ink-3">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums">{value}{suffix?<span className="ml-1 text-xs font-normal text-ink-3">{suffix}</span>:null}</p></div> }
function Outcome({value}:{value:string|null}) { const tone=value==="pass"?"text-ok bg-ok-soft":value==="violation"?"text-crit bg-crit-soft":value==="needs_review"?"text-warn bg-warn-soft":"text-ink-2 bg-subtle"; return <span className={`inline-flex rounded-full px-2 py-1 text-xs font-medium ${tone}`}>{value??"Pending"}</span> }

function formatTimestamp(value:string) { const date=new Date(value); if(Number.isNaN(date.getTime())) return "Invalid timestamp"; return new Intl.DateTimeFormat(undefined,{dateStyle:"medium",timeStyle:"medium",timeZoneName:"short"}).format(date); }
