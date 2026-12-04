import type { Metadata } from "next";
import { PoliciesView } from "@/components/policies/PoliciesView";

export const metadata: Metadata = { title: "Policies" };

export default function Page() {
  return <PoliciesView />;
}
