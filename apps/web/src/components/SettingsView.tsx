"use client";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { PageHeader } from "@/components/shell/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { Pill } from "@/components/ui/badges";

export function SettingsView() {
 const [state,setState]=useState<"idle"|"checking"|"ok"|"error">("idle");
 const [message,setMessage]=useState("");
 const test=async()=>{setState("checking");setMessage("");try{const base=process.env.NEXT_PUBLIC_API_BASE_URL;if(!base)throw new Error("NEXT_PUBLIC_API_BASE_URL is not configured.");const url=base.replace(/\/+$/,"").replace(/\/api\/v1$/,"")+"/health";const response=await fetch(url,{cache:"no-store"});if(!response.ok)throw new Error(`Health endpoint returned HTTP ${response.status}`);setState("ok");setMessage("API health endpoint responded successfully.");}catch(e){setState("error");setMessage(e instanceof Error?e.message:"Connection failed.");}};
 return <><PageHeader title="Settings" description="Runtime configuration and service connectivity"/>
 <div className="grid gap-4 lg:grid-cols-2"><Card><CardHeader title="Workspace configuration"/><dl className="space-y-3 p-4 text-sm"><div><dt className="text-xs text-ink-3">API base URL</dt><dd className="break-all font-mono">{process.env.NEXT_PUBLIC_API_BASE_URL||"Not configured"}</dd></div><div><dt className="text-xs text-ink-3">Workspace ID</dt><dd className="break-all font-mono">{process.env.NEXT_PUBLIC_WORKSPACE_ID||"Not configured"}</dd></div><div><dt className="text-xs text-ink-3">Environment</dt><dd>{process.env.NODE_ENV}</dd></div></dl></Card>
 <Card><CardHeader title="API connectivity" description="Checks the public health endpoint; no credentials are exposed."/><div className="space-y-3 p-4"><Pill tone={state==="ok"?"ok":state==="error"?"crit":"neutral"}>{state==="checking"?"Checking":state==="ok"?"Connected":state==="error"?"Unavailable":"Not checked"}</Pill><button type="button" onClick={test} disabled={state==="checking"} className="rounded-md bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-50">{state==="checking"?"Checking…":"Test API connection"}</button>{message?<p role="status" className="text-sm text-ink-2">{message}</p>:null}</div></Card>
 <Card><CardHeader title="Evaluation safety"/><div className="p-4 text-sm text-ink-2">Deterministic invariants are enforced by the backend. Semantic or hybrid checks that cannot be evaluated must remain needs_review or evaluation_error; the frontend does not reinterpret outcomes.</div></Card>
 <Card><CardHeader title="Unsupported configuration"/><div className="p-4 text-sm text-ink-2">Workspace membership, provider credentials, retention configuration, and role management do not currently have management endpoints in this API. These settings are displayed as unavailable rather than simulated.</div></Card></div></>;
}
