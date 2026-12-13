import type { Metadata } from "next";
import { LogScreen } from "@/components/log/log-screen";

export const metadata: Metadata = { title: "Log" };
export default function Page() {
  return <LogScreen />;
}
