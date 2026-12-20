"use client";

import { useState } from "react";
import type { Meal } from "@/lib/api";
import { mealNow } from "@/lib/format";
import { useMedia, useToday } from "@/lib/hooks";
import { PageHeader } from "../app-shell";
import { Card } from "../ui/card";
import { ChatDock } from "./chat-dock";
import { LogPanel, QuickTab, SavedTab, SearchTab, type LogMode } from "./log-panel";
import { MealChip } from "./logger";

export function LogScreen() {
  const today = useToday();
  const roomy = useMedia("(min-width: 80rem)"); // the width at which the chat docks
  const [meal, setMeal] = useState<Meal>(mealNow);
  const [mode, setMode] = useState<LogMode>("describe");
  if (!today) return null;
  const picker = <MealChip value={meal} onChange={setMeal} />;

  if (!roomy) {
    const pickMeal = mode === "search" || mode === "saved" || mode === "quick";
    return (
      <main className="fit-screen mx-auto flex w-full max-w-3xl flex-col px-4 pb-4 md:h-dvh md:px-6 md:pb-6">
        <PageHeader title="Log food">{pickMeal && picker}</PageHeader>
        <div className="flex min-h-0 flex-1 flex-col rounded-3xl border bg-card p-4">
          <LogPanel date={today} mode={mode} onMode={setMode} meal={meal} />
        </div>
      </main>
    );
  }
  // Everything the phone puts behind tabs, side by side.
  const heading = "mb-4 text-lg font-semibold";
  return (
    <main className="mr-[var(--dock)] px-8 pb-10">
      <PageHeader title="Log food">{picker}</PageHeader>
      <div className="grid grid-cols-2 items-start gap-5">
        <Card>
          <h2 className={heading}>Search</h2>
          <SearchTab date={today} meal={meal} />
        </Card>
        <div className="grid gap-5">
          <Card>
            <h2 className={heading}>Quick add</h2>
            <QuickTab date={today} meal={meal} />
          </Card>
          <Card>
            <h2 className={heading}>Saved meals</h2>
            <SavedTab date={today} meal={meal} />
          </Card>
        </div>
      </div>
      <ChatDock date={today} />
    </main>
  );
}
