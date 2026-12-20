import type { Metadata } from "next";
import { Suspense } from "react";
import { SettingsScreen } from "@/components/settings-screen";

export const metadata: Metadata = { title: "Settings" };
export default function Page() {
  // The open section is in the address (?s=targets), which is only known in the browser.
  return (
    <Suspense>
      <SettingsScreen />
    </Suspense>
  );
}
