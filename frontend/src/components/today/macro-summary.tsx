"use client";

import { CalendarDays, ChevronRight, Scale } from "lucide-react";
import type { Day } from "@/lib/api";
import { carbLabel, carbsOf, n0, n1, signed, toDisplay, weightUnit } from "@/lib/format";
import { useTrends, useUnits } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { useLogger } from "../log/logger";

const R = 52;
const LENGTH = 2 * Math.PI * R;

function Ring({ used, target }: { used: number; target: number }) {
  const left = target - used;
  const over = left < 0;
  const share = target > 0 ? Math.min(used / target, 1) : 0;
  return (
    <div
      role="img"
      aria-label={`${n0(used)} of ${n0(target)} calories, ${n0(Math.abs(left))} ${over ? "over" : "left"}`}
      className="relative size-36 shrink-0 md:size-48"
    >
      <svg viewBox="0 0 120 120" className="size-full -rotate-90">
        <defs>
          <linearGradient id="ring-fill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="var(--primary)" />
            <stop offset="100%" stopColor="var(--accent)" />
          </linearGradient>
        </defs>
        <circle cx="60" cy="60" r={R} fill="none" stroke="var(--raised)" strokeWidth="10" />
        <circle
          cx="60"
          cy="60"
          r={R}
          fill="none"
          stroke={over ? "var(--over)" : "url(#ring-fill)"}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={LENGTH}
          strokeDashoffset={LENGTH * (1 - share)}
          opacity={share > 0 ? 1 : 0}
          className="transition-[stroke-dashoffset] duration-500"
        />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span
          className={cn("text-4xl leading-none font-bold tracking-tight md:text-5xl", over && "text-over")}
        >
          {n0(Math.abs(left))}
        </span>
        <span className="mt-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase md:text-sm">
          kcal {over ? "over" : "left"}
        </span>
      </div>
    </div>
  );
}

function Macro({
  label,
  used,
  target,
  color,
}: {
  label: string;
  used: number;
  target: number;
  color: string;
}) {
  const left = target - used;
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-1">
        <span className="text-xs font-medium" style={{ color }}>
          {label}
        </span>
        <span className="truncate text-xs text-muted-foreground">
          {Math.round(left) >= 0 ? `${n0(left)} left` : `${n0(-left)} over`}
        </span>
      </div>
      <div
        aria-hidden
        className="mt-1.5 h-2 overflow-hidden rounded-full"
        style={{ background: `color-mix(in srgb, ${color} 16%, transparent)` }}
      >
        <div
          className="h-full rounded-full transition-[width] duration-500"
          style={{ width: `${target > 0 ? Math.min((used / target) * 100, 100) : 0}%`, background: color }}
        />
      </div>
      <p className="mt-1.5 text-sm">
        <span className="font-semibold">{n0(used)}</span>
        <span className="text-muted-foreground"> / {n0(target)} g</span>
      </p>
    </div>
  );
}

export function MacroSummary({ day }: { day: Day }) {
  const { consumed: c, target: t } = day;
  return (
    <section className="relative overflow-hidden rounded-3xl border bg-card p-5 md:p-7">
      <div
        aria-hidden
        className="pointer-events-none absolute -top-24 -left-16 size-72 rounded-full bg-primary-strong/25 blur-3xl"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute -right-20 -bottom-28 size-64 rounded-full bg-accent/10 blur-3xl"
      />
      <div className="relative flex items-center gap-5 md:gap-10">
        <Ring used={c.kcal} target={t.kcal} />
        <dl className="grid flex-1 gap-3 md:gap-5">
          <div>
            <dt className="text-xs text-muted-foreground md:text-sm">Eaten</dt>
            <dd className="text-xl font-semibold md:text-2xl">{n0(c.kcal)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground md:text-sm">Target</dt>
            <dd className="text-xl font-semibold md:text-2xl">{n0(t.kcal)}</dd>
          </div>
        </dl>
      </div>
      <div className="relative mt-5 grid grid-cols-3 gap-4 md:mt-7 md:gap-6">
        <Macro label="Protein" used={c.protein_g} target={t.protein_g} color="var(--protein)" />
        <Macro
          label={carbLabel(day.net_carbs)}
          used={carbsOf(c, day.net_carbs)}
          target={t.carb_g}
          color="var(--carbs)"
        />
        <Macro label="Fat" used={c.fat_g} target={t.fat_g} color="var(--fat)" />
      </div>
      {day.adjustment_kcal !== 0 && (
        <p className="relative mt-4 border-t pt-3 text-sm text-muted-foreground">
          Today&apos;s target includes {signed(day.adjustment_kcal)} kcal from your recovery plan.
        </p>
      )}
    </section>
  );
}

/** Two shortcuts under the summary: the 7-day budget, and a weigh-in in one tap. */
export function QuickTiles({ day }: { day: Day }) {
  const open = useLogger();
  const units = useUnits();
  const trends = useTrends(30);
  const r = day.rolling;
  const trend = trends.data?.summary.trend_kg;
  const weighedToday = trends.data?.weight.some((p) => p.date === day.date && p.raw_kg !== null);
  const week = !r.logged_days
    ? "Not started"
    : r.status === "on_track"
      ? "On track"
      : `${n0(Math.abs(r.balance_kcal))} ${r.status}`;
  const tile =
    "flex min-h-16 min-w-0 items-center gap-3 rounded-2xl border bg-card px-3.5 py-2.5 text-left transition-colors hover:bg-raised active:bg-raised";
  return (
    <div className="grid grid-cols-2 gap-3">
      <a href="#week" className={tile}>
        <span
          className={cn(
            "grid size-9 shrink-0 place-items-center rounded-xl",
            r.status === "over" ? "bg-over/15 text-over" : "bg-primary/15 text-primary",
          )}
        >
          <CalendarDays className="size-[1.125rem]" />
        </span>
        <span className="min-w-0">
          <span className="block text-xs text-muted-foreground">7-day budget</span>
          <span className="block truncate text-[0.9375rem] font-semibold">{week}</span>
        </span>
      </a>
      <button type="button" onClick={() => open({ mode: "weight" })} className={tile}>
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-protein/15 text-protein">
          <Scale className="size-[1.125rem]" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-xs text-muted-foreground">
            {weighedToday ? "Weighed in" : "Log weight"}
          </span>
          <span className="block truncate text-[0.9375rem] font-semibold">
            {trend ? `${n1(toDisplay(trend, units))} ${weightUnit(units)}` : "Add first"}
          </span>
        </span>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
      </button>
    </div>
  );
}
