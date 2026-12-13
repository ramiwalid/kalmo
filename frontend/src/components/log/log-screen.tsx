"use client";

import { mealNow } from "@/lib/format";
import { useMedia, useToday } from "@/lib/hooks";
import { PageHeader } from "../app-shell";
import { Card } from "../ui/card";
import { ChatDock } from "./chat-dock";
import { LogPanel, QuickTab, SavedTab, SearchTab } from "./log-panel";

export function LogScreen() {
  const today = useToday();
  const roomy = useMedia("(min-width: 80rem)"); // the width at which the chat docks
  if (!today) return null;
  if (!roomy) {
    return (
      <main className="mx-auto flex h-[calc(100dvh-env(safe-area-inset-top)-var(--nav-height)-var(--safe-bottom)-1px)] w-full max-w-3xl flex-col px-4 pb-4 md:h-dvh md:px-6 md:pb-6">
        <PageHeader title="Log food" />
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
          <LogPanel date={today} />
        </div>
      </main>
    );
  }
  // Everything the phone puts behind tabs, side by side.
  const heading = "mb-4 text-lg font-medium";
  return (
    <main className="mr-[var(--dock)] px-8 pb-10">
      <PageHeader title="Log food" />
      <div className="grid grid-cols-2 items-start gap-5">
        <Card>
          <h2 className={heading}>Search</h2>
          <SearchTab date={today} meal={mealNow()} />
        </Card>
        <div className="grid gap-5">
          <Card>
            <h2 className={heading}>Quick add</h2>
            <QuickTab date={today} meal={mealNow()} />
          </Card>
          <Card>
            <h2 className={heading}>Saved meals</h2>
            <SavedTab date={today} meal={mealNow()} />
          </Card>
        </div>
      </div>
      <ChatDock date={today} />
    </main>
  );
}
