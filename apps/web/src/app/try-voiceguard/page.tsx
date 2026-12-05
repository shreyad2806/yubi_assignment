import type { Metadata } from "next";
import { TryVoiceGuardView } from "@/components/TryVoiceGuardView";

export const metadata: Metadata = { title: "Try VoiceGuard" };

export default function Page() {
  return <TryVoiceGuardView />;
}
