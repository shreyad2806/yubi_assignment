import type { Metadata } from "next";
import { Suspense } from "react";
import { CallsExplorer } from "@/components/calls/CallsExplorer";
import { LoadingSkeleton } from "@/components/ui/states";

export const metadata: Metadata = { title: "Calls" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingSkeleton rows={8} label="Loading calls" />}>
      <CallsExplorer />
    </Suspense>
  );
}
