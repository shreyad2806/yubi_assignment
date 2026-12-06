"use client";
import { useAsync } from "@/lib/useAsync";
import { voiceguardApi } from "@/lib/api";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, Skeleton, EmptyState } from "@/components/ui/states";
import Link from "next/link";
import { ArrowRight, PlayCircle, FlaskConical } from "lucide-react";

export function OverviewView() {
  const { data, error, reload } = useAsync(async () => {
    const [summary, trends, findings] = await Promise.all([
      voiceguardApi.dashboard(30), voiceguardApi.trends(30),
      voiceguardApi.findings({ limit: 8, severity: "critical", status: "open" }),
    ]);
    return { summary, trends: trends.items, findings: findings.items };
  }, []);
  return <><PageHeader title="Overview" description="Your workspace command center for voice-agent safety." actions={<Link href="/try-voiceguard" className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-white transition-colors hover:bg-accent-strong"><PlayCircle className="size-4"/>Try VoiceGuard<ArrowRight className="size-4"/></Link>} />
    <section className="mb-5 overflow-hidden rounded-xl border border-accent-line bg-gradient-to-r from-accent-soft via-white to-white">
      <div className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <div className="max-w-2xl"><p className="text-xs font-semibold uppercase tracking-[0.12em] text-accent-strong">Start here</p><h2 className="mt-1 text-lg font-semibold tracking-tight text-ink">See VoiceGuard evaluate a conversation</h2><p className="mt-1 text-sm text-ink-2">Upload a synthetic CSV, run deterministic safety checks, then follow each result into its transcript, evidence, and evaluation history.</p></div>
        <div className="flex shrink-0 flex-wrap gap-2"><Link href="/try-voiceguard" className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-sm font-semibold text-white hover:bg-accent-strong"><PlayCircle className="size-4"/>Run a sample<ArrowRight className="size-4"/></Link><Link href="/evaluations" className="inline-flex h-10 items-center gap-2 rounded-md border border-line-strong bg-white px-3 text-sm font-medium text-ink-2 hover:bg-subtle"><FlaskConical className="size-4"/>View evaluations</Link></div>
      </div>
    </section>
    {error ? <Card><ErrorState title="Couldn't load dashboard" description={error.message} onRetry={reload}/></Card> : !data ? <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{Array.from({length:4},(_,i)=><Skeleton key={i} className="h-28"/>)}</div> : <>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["Calls ingested",data.summary.calls],["Findings",data.summary.findings],
          ["Open findings",data.summary.open_findings],["Violation rate",(data.summary.violation_rate*100).toFixed(1)+"%"],
        ].map(([label,value])=><Card key={label as string}><div className="p-4"><p className="text-xs text-ink-3">{label}</p><p className="mt-2 text-2xl font-semibold tnum">{value}</p></div></Card>)}
      </section>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card><CardHeader title="Evaluation trend" description="Daily evaluation and violation counts from persisted runs"/>
          {data.trends.length ? <div className="overflow-x-auto p-4"><table className="w-full text-sm"><thead><tr><th className="text-left">Date</th><th className="text-right">Evaluations</th><th className="text-right">Violations</th></tr></thead><tbody>{data.trends.map(x=><tr key={x.date} className="border-t border-line"><td className="py-2">{x.date}</td><td className="text-right tnum">{x.evaluations}</td><td className="text-right tnum">{x.violations}</td></tr>)}</tbody></table></div> : <EmptyState title="No evaluations in this period"/>}
        </Card>
        <Card><CardHeader title="Critical open findings" actions={<Link className="text-sm text-accent-strong" href="/calls">Browse calls</Link>}/>
          {data.findings.length ? <ul className="divide-y divide-line">{data.findings.map(f=><li key={f.id} className="p-3"><Link className="font-medium text-accent-strong" href={`/calls/${f.call_id}`}>{f.title || f.rule_key}</Link><p className="text-xs text-ink-3">{f.severity} · {f.outcome} · {new Date(f.created_at).toLocaleString()}</p></li>)}</ul> : <EmptyState title="No critical open findings"/>}
        </Card>
      </div>
      <p className="mt-3 text-xs text-ink-3">Metrics are calculated from the active workspace API. Latency percentiles and labelled precision/recall are not exposed by the current backend and are intentionally omitted.</p>
    </>}
  </>;
}
