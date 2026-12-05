import type { Metadata } from "next";
import { Suspense } from "react";
import { CallDetailView } from "@/components/calls/CallDetailView";
import { LoadingSkeleton } from "@/components/ui/states";
export async function generateMetadata({params}:{params:Promise<{callId:string}>}):Promise<Metadata>{const{callId}=await params;return{title:"Call "+callId};}
export default async function Page({params}:{params:Promise<{callId:string}>}){const{callId}=await params;return <Suspense fallback={<LoadingSkeleton rows={8} label="Loading call"/>}><CallDetailView callId={callId}/></Suspense>;}
