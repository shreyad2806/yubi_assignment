import Link from "next/link";
import { EmptyState } from "@/components/ui/states";

export default function NotFound() {
  return (
    <EmptyState
      title="Page not found"
      description="The page or record you requested doesn't exist in this demo workspace."
      action={<Link href="/" className="rounded-md bg-accent px-3.5 py-2 text-sm font-medium text-white hover:bg-accent-strong">Back to overview</Link>}
    />
  );
}
