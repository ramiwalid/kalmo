import type { Metadata } from "next";
import { SolverScreen } from "@/components/solver-screen";

export const metadata: Metadata = { title: "Solver" };
export default function Page() {
  return <SolverScreen />;
}
