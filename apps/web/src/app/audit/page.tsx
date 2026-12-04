import type { Metadata } from "next";
import { Suspense } from "react";
import { AuditView } from "@/components/audit/AuditView";
import { LoadingSkeleton } from "@/components/ui/states";

export const metadata: Metadata = { title: "Audit Log" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingSkeleton rows={8} label="Loading audit log" />}>
      <AuditView />
    </Suspense>
  );
}
