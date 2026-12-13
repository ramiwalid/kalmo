import type { Metadata } from "next";
import { ForgotScreen } from "@/components/auth/forgot-screen";

export const metadata: Metadata = { title: "Reset your password" };
export default function Page() {
  return <ForgotScreen />;
}
