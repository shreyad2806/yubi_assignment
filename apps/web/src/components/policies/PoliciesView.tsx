"use client";
import * as React from "react";
import { voiceguardApi } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card } from "@/components/ui/Card";
import { ErrorState, EmptyState, Skeleton } from "@/components/ui/states";

export function PoliciesView() {
 const [search,setSearch]=React.useState(""); const [status,setStatus]=React.useState("");
 const {data,error,isLoading,reload}=useAsync(()=>voiceguardApi.policies({limit:100,offset:0,search:search||undefined,status:status||undefined}),[search,status]);
 return <><PageHeader title="Policies" description="Live policies and immutable published versions"/>
 <Card><div className="flex flex-wrap gap-3 border-b border-line p-3"><label className="text-xs text-ink-3">Search<input className="mt-1 block rounded border border-line bg-surface px-3 py-2 text-sm" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Policy name or key"/></label><label className="text-xs text-ink-3">Status<select className="mt-1 block rounded border border-line bg-surface px-3 py-2 text-sm" value={status} onChange={e=>setStatus(e.target.value)}><option value="">All</option><option value="active">Active</option><option value="archived">Archived</option><option value="draft">Draft</option></select></label></div>
 {error?<ErrorState title="Couldn't load policies" description={error.message} onRetry={reload}/>:!data?<div className="p-4"><Skeleton className="h-48"/></div>:!data.items.length?<EmptyState title="No policies in this workspace"/>:
 <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm"><thead><tr className="border-b border-line text-xs text-ink-3"><th className="p-3">Policy</th><th className="p-3">Key</th><th className="p-3">Category</th><th className="p-3">Status</th><th className="p-3">Current version</th><th className="p-3">Updated</th></tr></thead><tbody>{data.items.map(p=><tr key={p.id} className="border-b border-line"><td className="p-3 font-medium">{p.name}</td><td className="p-3 font-mono text-xs">{p.policy_key}</td><td className="p-3">{p.category}</td><td className="p-3">{p.status}</td><td className="p-3">{p.current_version_number??"—"}</td><td className="p-3">{new Date(p.updated_at).toLocaleString()}</td></tr>)}</tbody></table></div>}
 <p className="border-t border-line p-3 text-xs text-ink-3">Policy mutations require publishing a new immutable version. This view is read-only until the create/version workflow is configured.</p>
 </Card></>;
}
