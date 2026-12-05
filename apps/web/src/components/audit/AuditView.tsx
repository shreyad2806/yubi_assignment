"use client";
import * as React from "react";
import { voiceguardApi } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card } from "@/components/ui/Card";
import { ErrorState, EmptyState, Skeleton } from "@/components/ui/states";

export function AuditView() {
 const [entity,setEntity]=React.useState("");
 const {data,error,isLoading,reload}=useAsync(()=>voiceguardApi.auditEvents({limit:100,offset:0,entity_type:entity||undefined}),[entity]);
 return <><PageHeader title="Audit Log" description="Workspace-scoped append-only audit events"/>
 <Card><div className="border-b border-line p-3"><label className="text-xs text-ink-3">Entity type<select className="ml-2 rounded border border-line bg-surface px-2 py-1 text-sm" value={entity} onChange={e=>setEntity(e.target.value)}><option value="">All entities</option>{["call","policy","evaluation_run","workspace","agent"].map(x=><option key={x}>{x}</option>)}</select></label></div>
 {error?<ErrorState title="Couldn't load audit events" description={error.message} onRetry={reload}/>:!data?<div className="p-4"><Skeleton className="h-48"/></div>:!data.items.length?<EmptyState title="No audit events"/>:
 <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead><tr className="border-b border-line text-xs text-ink-3"><th className="p-3">Timestamp</th><th className="p-3">Action</th><th className="p-3">Entity</th><th className="p-3">Entity ID</th><th className="p-3">Call</th><th className="p-3">Request ID</th></tr></thead><tbody>{data.items.map(e=><tr key={e.id} className="border-b border-line"><td className="p-3 whitespace-nowrap">{new Date(e.created_at).toLocaleString()}</td><td className="p-3 font-mono text-xs">{e.action}</td><td className="p-3">{e.entity_type}</td><td className="p-3 font-mono text-xs">{e.entity_id||"—"}</td><td className="p-3 font-mono text-xs">{e.call_id||"—"}</td><td className="p-3 font-mono text-xs">{e.request_id||"—"}</td></tr>)}</tbody></table></div>}
 </Card></>;
}
