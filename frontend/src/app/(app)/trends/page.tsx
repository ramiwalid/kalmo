import type { Metadata } from "next";
import { TrendsScreen } from "@/components/trends/trends-screen";

export const metadata: Metadata = { title: "Trends" };
export default function Page() {
  return <TrendsScreen />;
}
