"use client";
import Link from "next/link";
import { voiceguardApi } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, EmptyState, Skeleton } from "@/components/ui/states";

export function CallDetailView({callId}:{callId:string}) {
 const {data,error,isLoading,reload}=useAsync(()=>voiceguardApi.investigation(callId),[callId]);
 if(error)return <ErrorState title="Couldn't load call investigation" description={error.message} onRetry={reload}/>;
 if(isLoading||!data)return <Skeleton className="h-96"/>;
 const c=data.call;
 return <><Link href="/calls" className="mb-3 inline-block text-sm text-accent-strong">← All calls</Link>
 <PageHeader title={<span className="font-mono">{c.id}</span>} description={`${new Date(c.started_at).toLocaleString()} · agent ${c.agent_id} · ${c.direction} · ${c.status}`}/>
 <div className="grid gap-4 xl:grid-cols-2">
 <Card><CardHeader title="Transcript" description="Persisted transcript segments"/>
 {data.transcript.length?<ol className="divide-y divide-line">{data.transcript.map(s=><li key={s.id} className="p-3"><p className="mb-1 text-xs text-ink-3">{s.speaker} · {(s.start_offset_ms/1000).toFixed(1)}s</p><p className="whitespace-pre-wrap text-sm">{s.text}</p></li>)}</ol>:<EmptyState title="No transcript segments"/>}</Card>
 <Card><CardHeader title="Findings" description="Persisted policy outcomes"/>
 {data.findings.length?<ul className="divide-y divide-line">{data.findings.map(f=><li key={f.id} className="p-3"><p className="font-medium">{f.title||f.rule_key}</p><p className="text-xs text-ink-3">{f.severity} · {f.outcome} · {f.status}</p>{f.rationale?<p className="mt-2 text-sm">{f.rationale}</p>:null}</li>)}</ul>:<EmptyState title="No findings for this call"/>}</Card>
 </div>
 <Card className="mt-4"><CardHeader title="Evaluation history"/>{data.evaluations.length?<ul className="divide-y divide-line">{data.evaluations.map(r=><li key={r.id} className="p-3 text-sm"><Link href={`/evaluations?run=${r.id}`} className="font-mono text-accent-strong">{r.id}</Link><span className="ml-3">{r.overall_outcome} · {r.status} · {new Date(r.created_at).toLocaleString()}</span></li>)}</ul>:<EmptyState title="No evaluation runs"/>}</Card>
 </>;
}
