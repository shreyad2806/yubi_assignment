"use client";
import * as React from "react";
import { voiceguardApi } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, EmptyState, Skeleton } from "@/components/ui/states";

export function PoliciesView() {
 const [search,setSearch]=React.useState(""); const [status,setStatus]=React.useState("");
 const [selected,setSelected]=React.useState<string|null>(null);
 const [creating,setCreating]=React.useState(false);
 const [name,setName]=React.useState(""); const [category,setCategory]=React.useState("Conduct");
 const [severity,setSeverity]=React.useState("high"); const [phrase,setPhrase]=React.useState("");
 const [busy,setBusy]=React.useState(false); const [actionError,setActionError]=React.useState("");
 const {data,error,isLoading,reload}=useAsync(()=>voiceguardApi.policies({limit:100,offset:0,search:search||undefined,status:status||undefined}),[search,status]);
 const detail=useAsync(()=>selected?voiceguardApi.policy(selected):Promise.resolve(null),[selected]);
 const save=async(e:React.FormEvent)=>{e.preventDefault();setBusy(true);setActionError("");try{
   const rules={invariants:[{id:"REQUIRED-PHRASE",type:"deterministic",severity,condition:{operator:"must_contain",phrase}}]};
   const created=await voiceguardApi.createPolicy({name,category,description:"Created from the VoiceGuard console.",initial_version:{rules,severity,evaluation_mode:"deterministic",version_label:"v1",change_summary:"Initial policy version"}});
   setCreating(false);setName("");setPhrase("");setSelected(created.id);reload();
 }catch(err){setActionError(err instanceof Error?err.message:"Policy creation failed.");}finally{setBusy(false);}};
 const mutate=async(kind:"activate"|"archive")=>{if(!selected)return;setBusy(true);setActionError("");try{if(kind==="activate")await voiceguardApi.activatePolicy(selected);else await voiceguardApi.archivePolicy(selected,"Archived from the VoiceGuard console.");reload();}catch(err){setActionError(err instanceof Error?err.message:"Policy update failed.");}finally{setBusy(false);}};
 return <><PageHeader title="Policies" description="Workspace policies and immutable published versions" actions={<button onClick={()=>setCreating(v=>!v)} className="rounded-md bg-accent px-3 py-2 text-sm font-medium text-white">{creating?"Cancel":"Create deterministic policy"}</button>}/>
 {creating?<Card className="mb-4"><CardHeader title="Create deterministic policy" description="Creates and audits a new version-1 policy in this workspace."/><form onSubmit={save} className="grid gap-3 p-4 sm:grid-cols-2">
 <label className="text-xs text-ink-3">Policy name<input required minLength={3} value={name} onChange={e=>setName(e.target.value)} className="mt-1 block w-full rounded border border-line bg-surface px-3 py-2 text-sm"/></label>
 <label className="text-xs text-ink-3">Category<input required value={category} onChange={e=>setCategory(e.target.value)} className="mt-1 block w-full rounded border border-line bg-surface px-3 py-2 text-sm"/></label>
 <label className="text-xs text-ink-3">Severity<select value={severity} onChange={e=>setSeverity(e.target.value)} className="mt-1 block w-full rounded border border-line bg-surface px-3 py-2 text-sm">{["critical","high","medium","low"].map(x=><option key={x}>{x}</option>)}</select></label>
 <label className="text-xs text-ink-3">Required phrase<input required minLength={1} value={phrase} onChange={e=>setPhrase(e.target.value)} placeholder="phrase the agent must include" className="mt-1 block w-full rounded border border-line bg-surface px-3 py-2 text-sm"/></label>
 {actionError?<p role="alert" className="sm:col-span-2 text-sm text-crit">{actionError}</p>:null}
 <div className="sm:col-span-2"><button disabled={busy} className="rounded-md bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-50">{busy?"Saving…":"Create policy"}</button></div>
 </form></Card>:null}
 <Card><div className="flex flex-wrap gap-3 border-b border-line p-3"><label className="text-xs text-ink-3">Search<input className="mt-1 block rounded border border-line bg-surface px-3 py-2 text-sm" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Policy name or key"/></label><label className="text-xs text-ink-3">Status<select className="mt-1 block rounded border border-line bg-surface px-3 py-2 text-sm" value={status} onChange={e=>setStatus(e.target.value)}><option value="">All</option><option value="active">Active</option><option value="archived">Archived</option><option value="draft">Draft</option></select></label></div>
 {error?<ErrorState title="Couldn't load policies" description={error.message} onRetry={reload}/>:!data?<div className="p-4"><Skeleton className="h-48"/></div>:!data.items.length?<EmptyState title="No policies in this workspace"/>:
 <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm"><thead><tr className="border-b border-line text-xs text-ink-3"><th className="p-3">Policy</th><th className="p-3">Key</th><th className="p-3">Category</th><th className="p-3">Status</th><th className="p-3">Current version</th><th className="p-3">Updated</th></tr></thead><tbody>{data.items.map(p=><tr key={p.id} className={`border-b border-line ${selected===p.id?"bg-subtle":""}`}><td className="p-3"><button className="text-left font-medium text-accent-strong hover:underline" onClick={()=>setSelected(p.id)}>{p.name}</button></td><td className="p-3 font-mono text-xs">{p.policy_key}</td><td className="p-3">{p.category}</td><td className="p-3">{p.status}</td><td className="p-3">{p.current_version_number??"—"}</td><td className="p-3">{new Date(p.updated_at).toLocaleString()}</td></tr>)}</tbody></table></div>}
 </Card>
 {selected?<Card className="mt-4"><CardHeader title="Policy details" description={selected}/>
 {detail.error?<ErrorState title="Couldn't load policy details" description={detail.error.message} onRetry={detail.reload}/>:detail.isLoading||!detail.data?<div className="p-4"><Skeleton className="h-24"/></div>:<div className="space-y-3 p-4"><div className="flex flex-wrap gap-2"><span className="rounded bg-subtle px-2 py-1 text-xs">{detail.data.status}</span>{detail.data.current_version?<span className="rounded bg-subtle px-2 py-1 text-xs">v{detail.data.current_version.version_number} · {detail.data.current_version.evaluation_mode} · {detail.data.current_version.severity}</span>:null}</div><p className="text-sm">{detail.data.description||"No description"}</p><pre className="overflow-x-auto rounded bg-subtle p-3 text-xs">{JSON.stringify(detail.data.current_version?.rules??{},null,2)}</pre><div className="flex gap-2">{detail.data.status!=="active"?<button disabled={busy} onClick={()=>mutate("activate")} className="rounded bg-accent px-3 py-2 text-xs text-white">Activate policy</button>:null}{detail.data.status!=="archived"?<button disabled={busy} onClick={()=>mutate("archive")} className="rounded border border-line px-3 py-2 text-xs">Archive policy</button>:null}</div>{actionError?<p role="alert" className="text-sm text-crit">{actionError}</p>:null}</div>}</Card>:null}
 <p className="mt-3 text-xs text-ink-3">Published versions are immutable. Creating, activating, and archiving policies use audited backend operations; this screen does not edit historical versions in place.</p>
 </>;
}
