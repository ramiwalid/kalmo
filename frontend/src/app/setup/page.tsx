import type { Metadata } from "next";
import { SetupScreen } from "@/components/settings-screen";

export const metadata: Metadata = { title: "Set up" };
export default function Page() {
  return <SetupScreen />;
}
