"use client";

import { ErrorState } from "@/components/ui/states";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return <ErrorState title="This page failed to load" description="An unexpected error occurred while rendering. Your data was not changed." onRetry={reset} />;
}
