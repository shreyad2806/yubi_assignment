import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/shell/AppShell";
export const metadata: Metadata = { title: { default: "VoiceGuard", template: "%s · VoiceGuard" }, description: "AI Voice Agent Safety & Invariant Verification Platform" };
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body><AppShell>{children}</AppShell></body></html>;}
