"use client";
import { useAsync } from "@/lib/useAsync";
import { voiceguardApi } from "@/lib/api";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, Skeleton, EmptyState } from "@/components/ui/states";
import Link from "next/link";

export function OverviewView() {
  const { data, error, isLoading, reload } = useAsync(async () => {
    const [summary, trends, findings] = await Promise.all([
      voiceguardApi.dashboard(30), voiceguardApi.trends(30),
      voiceguardApi.findings({ limit: 8, severity: "critical", status: "open" }),
    ]);
    return { summary, trends: trends.items, findings: findings.items };
  }, []);
  return <><PageHeader title="Overview" description="Live workspace safety and evaluation metrics · last 30 days" />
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
