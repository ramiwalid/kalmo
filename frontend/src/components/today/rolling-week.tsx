import type { Day } from "@/lib/api";
import { fmtDate, n0 } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Card } from "../ui/card";

/** Each bar is one day's intake; the line across is that day's target. */
export function RollingWeek({ rolling, date }: { rolling: Day["rolling"]; date: string }) {
  const { balance_kcal: balance, status, days } = rolling;
  const top = Math.max(...days.map((d) => Math.max(d.consumed_kcal, d.target_kcal)), 1) * 1.05;
  const text = {
    on_track: "On track over the last 7 days",
    over: `${n0(Math.abs(balance))} kcal over across the last 7 days`,
    under: `${n0(Math.abs(balance))} kcal under across the last 7 days`,
  }[status];

  return (
    <Card id="week" className="flex scroll-mt-4 items-end gap-4 md:flex-col md:items-stretch md:gap-5">
      <div className="min-w-0 flex-1 md:flex-none">
        <h2 className="text-sm text-muted-foreground md:text-base">Rolling week</h2>
        <p className="mt-1 leading-snug font-medium text-balance md:text-xl">
          {rolling.logged_days ? text : "Log a day to start your week"}
        </p>
        {rolling.logged_days > 0 && (
          <p className="mt-1 text-xs text-muted-foreground md:text-sm">
            {n0(rolling.consumed_kcal)} of {n0(rolling.budget_kcal)} kcal, {rolling.logged_days}{" "}
            {rolling.logged_days === 1 ? "day" : "days"} logged
          </p>
        )}
      </div>
      <ol className="flex shrink-0 gap-1.5 md:flex-1 md:gap-3" aria-label="Daily calories">
        {days.map((d) => {
          const over = d.consumed_kcal > d.target_kcal * 1.05;
          const label = `${fmtDate(d.date, { weekday: "long" })}: ${d.consumed_kcal ? `${n0(d.consumed_kcal)} of ${n0(d.target_kcal)} kcal` : "not logged"}`;
          return (
            <li
              key={d.date}
              title={label}
              className="grid justify-items-center gap-1 md:flex-1 md:grid-rows-[1fr_auto] md:gap-2"
            >
              <span className="sr-only">{label}</span>
              <span
                aria-hidden
                className="relative block h-14 w-5 md:h-full md:min-h-32 md:w-full md:max-w-14"
              >
                <span
                  className={cn(
                    "absolute inset-x-0.5 bottom-0 rounded-t-[4px]",
                    over ? "bg-over" : "bg-gradient-to-t from-primary-strong to-primary",
                  )}
                  style={{ height: `${(d.consumed_kcal / top) * 100}%` }}
                />
                <span
                  className="absolute inset-x-0 h-px bg-foreground/70 ring-1 ring-card"
                  style={{ bottom: `${(d.target_kcal / top) * 100}%` }}
                />
              </span>
              <span
                aria-hidden
                className={cn(
                  "text-xs md:text-sm",
                  d.date === date ? "text-foreground" : "text-muted-foreground",
                )}
              >
                {fmtDate(d.date, { weekday: "narrow" })}
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
