"use client";

import { Minus, Plus, Scale } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { addDays, n1, shortDate, toDisplay, toKg, weightUnit } from "@/lib/format";
import { useTrends, useUnits, useWeighIn } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { useLogger } from "../log/logger";
import { Button } from "../ui/button";
import { Input } from "../ui/field";

export function WeighInButton({ className, label = "Log weight" }: { className?: string; label?: string }) {
  const open = useLogger();
  return (
    <Button variant="secondary" className={className} onClick={() => open({ mode: "weight" })}>
      <Scale /> {label}
    </Button>
  );
}

/** Starts from the last weigh-in, so most mornings it's a nudge and a tap. */
export function WeighInForm({ today, onDone }: { today: string; onDone: () => void }) {
  const units = useUnits();
  const unit = weightUnit(units);
  const weigh = useWeighIn();
  const trends = useTrends(30);
  const last = trends.data?.weight.findLast((p) => p.raw_kg !== null);
  const start = last?.raw_kg ? n1(toDisplay(last.raw_kg, units)).replaceAll(",", "") : "";
  const [value, setValue] = useState<string | null>(null);
  const [date, setDate] = useState(today);
  const shown = value ?? start;
  const kg = toKg(Number(shown), units);
  const valid = kg >= 30 && kg <= 350 && date && date <= today;
  const replaces = trends.data?.weight.find((p) => p.date === date && p.raw_kg !== null);

  const step = (d: number) => {
    const next = Math.round((Number(shown || 0) + d) * 10) / 10;
    if (next > 0) setValue(next.toFixed(1));
  };
  const yesterday = addDays(today, -1);

  return (
    <form
      className="grid gap-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        weigh.mutate({ date, weight_kg: Math.round(kg * 100) / 100 });
        toast.success(`Logged ${n1(Number(shown))} ${unit}`);
        onDone();
      }}
    >
      <div className="grid justify-items-center gap-3 rounded-3xl border bg-[radial-gradient(80%_100%_at_50%_0%,rgb(91_76_240/0.16),transparent)] px-4 py-6">
        <div className="flex w-full items-center justify-center gap-3">
          <Button
            variant="secondary"
            size="icon"
            aria-label={`0.1 ${unit} less`}
            className="size-12 shrink-0 rounded-full"
            onClick={() => step(-0.1)}
          >
            <Minus />
          </Button>
          <label className="relative min-w-0">
            <span className="sr-only">Weight in {unit}</span>
            <input
              inputMode="decimal"
              autoComplete="off"
              placeholder="0.0"
              value={shown}
              onFocus={(e) => e.target.select()}
              onChange={(e) => {
                const v = e.target.value.replace(",", ".");
                if (/^\d*\.?\d*$/.test(v)) setValue(v);
              }}
              className="w-[6ch] bg-transparent text-center text-5xl font-semibold tracking-tight placeholder:text-zinc-600 focus-visible:outline-none"
            />
          </label>
          <Button
            variant="secondary"
            size="icon"
            aria-label={`0.1 ${unit} more`}
            className="size-12 shrink-0 rounded-full"
            onClick={() => step(0.1)}
          >
            <Plus />
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          {unit}
          {last?.raw_kg && ` · last ${n1(toDisplay(last.raw_kg, units))} on ${shortDate(last.date)}`}
        </p>
      </div>

      <div className="grid grid-cols-[auto_auto_minmax(0,1fr)] gap-2">
        {[
          [today, "Today"],
          [yesterday, "Yesterday"],
        ].map(([d, label]) => (
          <button
            key={d}
            type="button"
            aria-pressed={date === d}
            onClick={() => setDate(d)}
            className={cn(
              "h-11 rounded-xl border px-3.5 text-sm font-medium transition-colors",
              date === d ? "border-primary/60 bg-primary/12" : "text-muted-foreground hover:bg-raised",
            )}
          >
            {label}
          </button>
        ))}
        <Input
          type="date"
          aria-label="Date"
          max={today}
          value={date}
          onChange={(e) => setDate(e.target.value)}
          className={cn("min-w-0 px-2", date !== today && date !== yesterday && "border-primary/60")}
        />
      </div>

      <p className="-mt-2 text-sm text-pretty text-muted-foreground">
        {replaces?.raw_kg
          ? `Replaces ${n1(toDisplay(replaces.raw_kg, units))} ${unit} already logged for ${date === today ? "today" : shortDate(date)}.`
          : "Weigh in any time of day. The trend line evens out daily swings."}
      </p>

      <Button type="submit" size="lg" disabled={!valid}>
        Save weight
      </Button>
    </form>
  );
}
