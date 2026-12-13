import type { Metadata } from "next";
import { ResetScreen } from "@/components/auth/reset-screen";

export const metadata: Metadata = { title: "Choose a new password" };
export default function Page() {
  return <ResetScreen />;
}
