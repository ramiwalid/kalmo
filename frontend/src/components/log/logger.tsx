"use client";

import { Check } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import type { Meal } from "@/lib/api";
import { dayName, MEAL_LABEL, MEALS, mealNow, n0 } from "@/lib/format";
import { useToday } from "@/lib/hooks";
import { Button } from "../ui/button";
import { Sheet } from "../ui/sheet";
import { LogPanel, type LogMode, type Logged } from "./log-panel";

type Open = (o?: { mode?: LogMode; meal?: Meal; date?: string }) => void;
const LoggerContext = createContext<Open | null>(null);

/** Opens the one sheet everything is logged from: foods by any method, or a weigh-in. */
export function useLogger(): Open {
  const open = useContext(LoggerContext);
  if (!open) throw new Error("useLogger needs LoggerProvider");
  return open;
}

const LAST_MODE = "kalmo:log-mode";
const FOOD_MODES: LogMode[] = ["search", "describe", "saved", "quick"];

function lastMode(): LogMode {
  try {
    const saved = localStorage.getItem(LAST_MODE) as LogMode | null;
    return saved && FOOD_MODES.includes(saved) ? saved : "search";
  } catch {
    return "search";
  }
}

type State = { open: boolean; mode: LogMode; meal: Meal; date: string; session: number };

export function LoggerProvider({ children }: { children: ReactNode }) {
  const today = useToday();
  const [s, setS] = useState<State>({ open: false, mode: "search", meal: "breakfast", date: "", session: 0 });
  const [added, setAdded] = useState({ count: 0, kcal: 0 });

  const open = useCallback<Open>(
    (o = {}) => {
      setAdded({ count: 0, kcal: 0 });
      setS((p) => ({
        open: true,
        mode: o.mode ?? lastMode(),
        meal: o.meal ?? mealNow(),
        date: o.date ?? today,
        session: p.session + 1,
      }));
    },
    [today],
  );
  const close = () => setS((p) => ({ ...p, open: false }));
  const setMode = (mode: LogMode) => {
    setS((p) => ({ ...p, mode }));
    if (FOOD_MODES.includes(mode)) {
      try {
        localStorage.setItem(LAST_MODE, mode);
      } catch {}
    }
  };
  const onLogged = (l: Logged) => {
    if (l.kind === "weight") return close();
    setAdded((a) => ({ count: a.count + l.count, kcal: a.kcal + l.kcal }));
  };

  const date = s.date || today;
  const when = date && date !== today ? ` · ${dayName(date, today)}` : "";
  const pickMeal = s.mode === "search" || s.mode === "saved" || s.mode === "quick";

  return (
    <LoggerContext value={open}>
      {children}
      <Sheet
        full
        open={s.open}
        onOpenChange={(o) => (o ? setS((p) => ({ ...p, open: true })) : close())}
        title={s.mode === "weight" ? "Log weight" : `Log food${when}`}
        action={pickMeal && <MealChip value={s.meal} onChange={(meal) => setS((p) => ({ ...p, meal }))} />}
      >
        {date && (
          <LogPanel
            key={s.session}
            date={date}
            mode={s.mode}
            onMode={setMode}
            meal={s.meal}
            onLogged={onLogged}
          />
        )}
        {added.count > 0 && s.mode !== "weight" && (
          <div className="mt-3 flex shrink-0 items-center gap-3 rounded-2xl border border-protein/25 bg-protein/8 py-1.5 pr-1.5 pl-4">
            <Check className="size-4 shrink-0 text-protein" />
            <p className="min-w-0 flex-1 truncate text-sm">
              {added.count} {added.count === 1 ? "item" : "items"} added ·{" "}
              <span className="font-semibold">{n0(added.kcal)} kcal</span>
            </p>
            <Button onClick={close}>Done</Button>
          </div>
        )}
      </Sheet>
    </LoggerContext>
  );
}

/** Which meal the food goes to, as a compact pill. */
export function MealChip({ value, onChange }: { value: Meal; onChange: (m: Meal) => void }) {
  return (
    <label className="relative shrink-0">
      <span className="sr-only">Meal</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as Meal)}
        className="h-11 appearance-none rounded-full border border-input bg-raised pr-8 pl-4 font-medium"
      >
        {MEALS.map((m) => (
          <option key={m} value={m}>
            {MEAL_LABEL[m]}
          </option>
        ))}
      </select>
      <svg
        aria-hidden
        viewBox="0 0 16 16"
        className="pointer-events-none absolute top-1/2 right-3 size-3.5 -translate-y-1/2 text-muted-foreground"
      >
        <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.8" />
      </svg>
    </label>
  );
}
