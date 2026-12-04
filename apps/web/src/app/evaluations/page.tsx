import type { Metadata } from "next";
import { Suspense } from "react";
import { EvaluationsView } from "@/components/evals/EvaluationsView";
import { LoadingSkeleton } from "@/components/ui/states";

export const metadata: Metadata = { title: "Evaluations" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingSkeleton rows={8} label="Loading evaluations" />}>
      <EvaluationsView />
    </Suspense>
  );
}
