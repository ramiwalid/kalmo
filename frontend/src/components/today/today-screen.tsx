"use client";

import { ChevronLeft, ChevronRight, Coffee, Cookie, Moon, Plus, Salad, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { api, type Day, type LogEntry, type Meal } from "@/lib/api";
import { addDays, carbsOf, dayName, fmtDate, foodName, MEAL_LABEL, MEALS, n0 } from "@/lib/format";
import { useAction, useDay, useToday } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { ChatDock } from "../log/chat-dock";
import { useLogger } from "../log/logger";
import { Button } from "../ui/button";
import { Card, Skeleton } from "../ui/card";
import { Field, Input } from "../ui/field";
import { SupplementsCard } from "../supplements";
import { Sheet } from "../ui/sheet";
import { CheckInCard } from "./check-in-card";
import { EntrySheet } from "./entry-sheet";
import { MacroSummary, QuickTiles } from "./macro-summary";
import { RecoveryCard } from "./recovery";
import { RollingWeek } from "./rolling-week";
import { WeightCard } from "./weight-card";

const MEAL_STYLE: Record<Meal, { icon: LucideIcon; tone: string }> = {
  breakfast: { icon: Coffee, tone: "bg-orange-400/15 text-orange-300" },
  lunch: { icon: Salad, tone: "bg-lime-400/15 text-lime-300" },
  dinner: { icon: Moon, tone: "bg-violet-400/15 text-violet-300" },
  snack: { icon: Cookie, tone: "bg-pink-400/15 text-pink-300" },
};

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
  const log = useLogger();
  const [editing, setEditing] = useState<LogEntry | null>(null);
  const isToday = date === today;

  // An overshoot is usually dealt with the morning after.
  const carried =
    isToday && yesterday.data?.overshoot_kcal && !yesterday.data.active_plan ? yesterday.data : null;

  return (
    <main className="mx-auto max-w-2xl px-4 md:mx-0 md:max-w-none md:px-6 xl:mr-[var(--dock)] xl:px-8">
      <header className="flex min-h-16 items-center justify-between gap-3 md:min-h-20">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight">{dayName(date, today)}</h1>
          <p className="text-sm text-muted-foreground">
            {fmtDate(date, { weekday: isToday ? "long" : undefined, month: "long", day: "numeric" })}
          </p>
        </div>
        <div className="flex items-center gap-1">
          {!isToday && (
            <Button variant="soft" className="h-11 rounded-full px-4 text-sm" onClick={() => onDate(today)}>
              Today
            </Button>
          )}
          <div className="flex items-center rounded-full border bg-card">
            <Button
              variant="ghost"
              size="icon"
              aria-label="Previous day"
              className="rounded-full"
              onClick={() => onDate(addDays(date, -1))}
            >
              <ChevronLeft />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Next day"
              className="rounded-full"
              disabled={isToday}
              onClick={() => onDate(addDays(date, 1))}
            >
              <ChevronRight />
            </Button>
          </div>
        </div>
      </header>

      <div className="@container">
        {day.data ? (
          <div className="grid grid-cols-1 gap-4 md:gap-5 @2xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
            <div className="grid content-start gap-4 md:gap-5">
              <MacroSummary day={day.data} />
              <QuickTiles day={day.data} />
              {day.data.overshoot_kcal > 0 && <RecoveryCard day={day.data} today={today} />}
              {carried && <RecoveryCard day={carried} today={today} />}
              {isToday && (
                <div className="empty:hidden">
                  <CheckInCard />
                </div>
              )}
              <Diary day={day.data} onAdd={(meal) => log({ meal, date })} onEdit={setEditing} />
            </div>
            <div className="grid content-start gap-4 md:gap-5">
              <SupplementsCard date={date} />
              <RollingWeek rolling={day.data.rolling} date={date} />
              <WeightCard />
            </div>
          </div>
        ) : day.isError ? (
          <Card className="grid justify-items-start gap-3">
            <p className="text-muted-foreground">
              This day isn&apos;t saved on this device and couldn&apos;t be loaded.
            </p>
            <Button variant="secondary" onClick={() => day.refetch()}>
              Try again
            </Button>
          </Card>
        ) : (
          <div className="grid gap-4">
            <Skeleton className="h-72 rounded-3xl" />
            <Skeleton className="h-16" />
            <Skeleton className="h-80" />
          </div>
        )}
      </div>
      <ChatDock date={date} />
      <EntrySheet entry={editing} onClose={() => setEditing(null)} />
    </main>
  );
}

/** All four meals in one card: what's in each, and a + to add to it. */
function Diary({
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
    <section aria-label="Meals" className="overflow-hidden rounded-2xl border bg-card">
      {MEALS.map((meal) => {
        const entries = day.entries.filter((e) => e.meal === meal);
        const kcal = entries.reduce((s, e) => s + e.kcal, 0);
        const savable = entries.filter((e) => e.food_id && e.grams).length > 0;
        const { icon: Icon, tone } = MEAL_STYLE[meal];
        return (
          <div key={meal} className="border-b last:border-b-0">
            <div className="flex min-h-16 items-center gap-3 py-2 pr-2 pl-4 md:pl-5">
              <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl", tone)}>
                <Icon className="size-5" />
              </span>
              <div className="min-w-0 flex-1">
                <h2 className="leading-tight font-semibold">{MEAL_LABEL[meal]}</h2>
                <p className="text-sm text-muted-foreground">
                  {entries.length > 0 ? (
                    <>
                      <span className="font-medium text-foreground">{n0(kcal)}</span> kcal
                    </>
                  ) : (
                    "Nothing yet"
                  )}
                </p>
              </div>
              {savable && (
                <Button
                  variant="ghost"
                  className="px-3 text-sm font-normal"
                  aria-label={`Save ${MEAL_LABEL[meal].toLowerCase()} as a meal`}
                  onClick={() => setSaving(meal)}
                >
                  Save
                </Button>
              )}
              <Button
                variant="soft"
                size="icon"
                aria-label={`Add to ${MEAL_LABEL[meal].toLowerCase()}`}
                className="rounded-full"
                onClick={() => onAdd(meal)}
              >
                <Plus className="!size-5" />
              </Button>
            </div>
            {entries.length > 0 && (
              <ul className="pb-2">
                {entries.map((e) => (
                  <li key={e.id}>
                    <button
                      type="button"
                      onClick={() => onEdit(e)}
                      className="flex min-h-13 w-full items-center justify-between gap-4 py-1.5 pr-4 pl-[4.25rem] text-left transition-colors hover:bg-raised active:bg-raised md:pr-5 md:pl-[4.5rem]"
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-[0.9375rem]">{foodName(e.description)}</span>
                        <span className="text-xs text-muted-foreground">
                          {e.grams ? `${n0(e.grams)} g · ` : ""}
                          {n0(e.protein_g)} P · {n0(carbsOf(e, day.net_carbs))} C · {n0(e.fat_g)} F
                        </span>
                      </span>
                      <span className="shrink-0 text-[0.9375rem] font-medium">{n0(e.kcal)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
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
    </section>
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
