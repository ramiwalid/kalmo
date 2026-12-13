"use client";

import { ChevronLeft, ChevronRight, Plus, Settings } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { api, type Day, type LogEntry, type Meal } from "@/lib/api";
import { addDays, dayName, fmtDate, foodName, MEAL_LABEL, MEALS, n0, shortDate } from "@/lib/format";
import { useAction, useDay, useToday } from "@/lib/hooks";
import { PageHeader } from "../app-shell";
import { ChatDock } from "../log/chat-dock";
import { LogPanel } from "../log/log-panel";
import { Button } from "../ui/button";
import { Card, Skeleton } from "../ui/card";
import { Field, Input } from "../ui/field";
import { Sheet } from "../ui/sheet";
import { CheckInCard } from "./check-in-card";
import { EntrySheet } from "./entry-sheet";
import { MacroSummary } from "./macro-summary";
import { RecoveryCard } from "./recovery";
import { RollingWeek } from "./rolling-week";
import { WeightCard } from "./weight-card";

export function TodayScreen() {
  const today = useToday();
  const [picked, setPicked] = useState<string | null>(null);
  const date = picked ?? today;
  if (!today) return null;
  return <DayView date={date} today={today} onDate={(d) => setPicked(d === today ? null : d)} />;
}

function DayView({ date, today, onDate }: { date: string; today: string; onDate: (d: string) => void }) {
  const day = useDay(date);
  const yesterday = useDay(addDays(today, -1));
  const [adding, setAdding] = useState<Meal | null>(null);
  const [editing, setEditing] = useState<LogEntry | null>(null);
  const isToday = date === today;

  // An overshoot is usually dealt with the morning after.
  const carried =
    isToday && yesterday.data?.overshoot_kcal && !yesterday.data.active_plan ? yesterday.data : null;

  return (
    <main className="px-4 md:px-6 xl:mr-[var(--dock)] xl:px-8">
      <PageHeader title={dayName(date, today)}>
        <div className="flex items-center">
          <Button
            variant="ghost"
            size="icon"
            aria-label="Previous day"
            onClick={() => onDate(addDays(date, -1))}
          >
            <ChevronLeft />
          </Button>
          <span className="min-w-14 text-center text-sm text-muted-foreground">{shortDate(date)}</span>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Next day"
            disabled={isToday}
            onClick={() => onDate(addDays(date, 1))}
          >
            <ChevronRight />
          </Button>
          <Button asChild variant="ghost" size="icon" className="-mr-2 md:hidden">
            <Link href="/settings" aria-label="Settings">
              <Settings />
            </Link>
          </Button>
        </div>
      </PageHeader>

      <div className="@container">
        <div className="grid grid-cols-1 gap-4 md:gap-5 @2xl:grid-cols-2 @2xl:[&>.span]:col-span-2">
          {day.data ? (
            <>
              <div className="span">
                <MacroSummary day={day.data} />
              </div>
              {day.data.overshoot_kcal > 0 && (
                <div className="span">
                  <RecoveryCard day={day.data} today={today} />
                </div>
              )}
              {carried && (
                <div className="span">
                  <RecoveryCard day={carried} today={today} />
                </div>
              )}
              {isToday && (
                <div className="span empty:hidden">
                  <CheckInCard />
                </div>
              )}
              <RollingWeek rolling={day.data.rolling} date={date} />
              <WeightCard today={today} />
              <Meals day={day.data} onAdd={setAdding} onEdit={setEditing} />
            </>
          ) : day.isError ? (
            <Card className="span grid justify-items-start gap-3">
              <p className="text-muted-foreground">
                This day isn&apos;t saved on this device and couldn&apos;t be loaded.
              </p>
              <Button variant="secondary" onClick={() => day.refetch()}>
                Try again
              </Button>
            </Card>
          ) : (
            <>
              <Skeleton className="span h-64" />
              <Skeleton className="h-64" />
              <Skeleton className="h-64" />
            </>
          )}
        </div>
      </div>
      <ChatDock date={date} />

      <Sheet
        open={adding !== null}
        onOpenChange={(open) => !open && setAdding(null)}
        title={adding ? `Add to ${MEAL_LABEL[adding].toLowerCase()}` : "Log food"}
      >
        {adding && <LogPanel date={date} meal={adding} onLogged={() => setAdding(null)} />}
      </Sheet>
      <EntrySheet entry={editing} onClose={() => setEditing(null)} />
    </main>
  );
}

function Meals({
  day,
  onAdd,
  onEdit,
}: {
  day: Day;
  onAdd: (m: Meal) => void;
  onEdit: (e: LogEntry) => void;
}) {
  const [saving, setSaving] = useState<Meal | null>(null);
  return (
    <>
      {MEALS.map((meal) => {
        const entries = day.entries.filter((e) => e.meal === meal);
        const kcal = entries.reduce((s, e) => s + e.kcal, 0);
        const savable = entries.filter((e) => e.food_id && e.grams).length > 0;
        return (
          <Card key={meal} className="flex flex-col p-0 md:p-0">
            <div className="flex min-h-13 items-center gap-2 pr-1 pl-4 md:min-h-16 md:pr-2 md:pl-6">
              <h2 className="font-medium md:text-lg">{MEAL_LABEL[meal]}</h2>
              {entries.length > 0 && (
                <span className="text-sm text-muted-foreground md:text-base">{n0(kcal)} kcal</span>
              )}
              <span className="flex-1" />
              {savable && (
                <Button variant="ghost" className="px-2 text-sm font-normal" onClick={() => setSaving(meal)}>
                  Save as meal
                </Button>
              )}
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Add to ${MEAL_LABEL[meal].toLowerCase()}`}
                onClick={() => onAdd(meal)}
              >
                <Plus />
              </Button>
            </div>
            {entries.length > 0 && (
              <ul className="pb-2 md:pb-3">
                {entries.map((e) => (
                  <li key={e.id}>
                    <button
                      type="button"
                      onClick={() => onEdit(e)}
                      className="flex min-h-12 w-full items-center justify-between gap-4 px-4 py-1.5 text-left hover:bg-raised md:min-h-14 md:px-6"
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-[0.9375rem] md:text-base">
                          {foodName(e.description)}
                        </span>
                        <span className="text-xs text-muted-foreground md:text-sm">
                          {e.grams ? `${n0(e.grams)} g · ` : ""}
                          {n0(e.protein_g)} P · {n0(e.carb_g)} C · {n0(e.fat_g)} F
                        </span>
                      </span>
                      <span className="text-[0.9375rem] md:text-lg">{n0(e.kcal)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {entries.length === 0 && (
              <button
                type="button"
                onClick={() => onAdd(meal)}
                className="mx-4 mb-4 min-h-12 flex-1 rounded-lg border border-dashed border-input px-4 text-left text-[0.9375rem] text-muted-foreground hover:bg-raised hover:text-foreground md:mx-6 md:mb-6 md:min-h-20 md:text-center"
              >
                Add {meal === "snack" ? "a snack" : meal}
              </button>
            )}
          </Card>
        );
      })}
      <Sheet open={saving !== null} onOpenChange={(open) => !open && setSaving(null)} title="Save as meal">
        {saving && (
          <SaveMeal
            name={`${fmtDate(day.date, { weekday: "long" })} ${MEAL_LABEL[saving].toLowerCase()}`}
            entries={day.entries.filter((e) => e.meal === saving)}
            onDone={() => setSaving(null)}
          />
        )}
      </Sheet>
    </>
  );
}

function SaveMeal({
  name: initial,
  entries,
  onDone,
}: {
  name: string;
  entries: LogEntry[];
  onDone: () => void;
}) {
  const [name, setName] = useState(initial);
  const items = entries.flatMap((e) =>
    e.food_id && e.grams ? [{ food_id: e.food_id, grams: e.grams }] : [],
  );
  const save = useAction((n: string) => api.post("/meals", { name: n, items }), ["meals"]);
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(name.trim(), {
          onSuccess: () => {
            toast.success("Saved. Find it under Meals when you log.");
            onDone();
          },
        });
      }}
    >
      <Field
        label="Name"
        hint={items.length < entries.length ? "Quick-added calories aren't included." : undefined}
      >
        {(id) => (
          <Input
            id={id}
            value={name}
            maxLength={80}
            autoFocus
            onFocus={(e) => e.target.select()}
            onChange={(e) => setName(e.target.value)}
          />
        )}
      </Field>
      <Button type="submit" size="lg" disabled={!name.trim() || save.isPending}>
        Save {items.length} {items.length === 1 ? "item" : "items"}
      </Button>
    </form>
  );
}
