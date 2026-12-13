import type { Day } from "@/lib/api";
import { n0, signed } from "@/lib/format";
import { Card } from "../ui/card";

const R = 54;
const LENGTH = 2 * Math.PI * R;

function Ring({ used, target }: { used: number; target: number }) {
  const left = target - used;
  const over = left < 0;
  const share = target > 0 ? Math.min(used / target, 1) : 0;
  return (
    <div
      role="img"
      aria-label={`${n0(used)} of ${n0(target)} calories, ${n0(Math.abs(left))} ${over ? "over" : "left"}`}
      className="relative size-40 shrink-0 md:size-52"
    >
      <svg viewBox="0 0 120 120" className="size-full -rotate-90">
        <circle cx="60" cy="60" r={R} fill="none" stroke="var(--border)" strokeWidth="7" />
        <circle
          cx="60"
          cy="60"
          r={R}
          fill="none"
          stroke={over ? "var(--over)" : "var(--primary)"}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={LENGTH}
          strokeDashoffset={LENGTH * (1 - share)}
          opacity={share > 0 ? 1 : 0}
          className="transition-[stroke-dashoffset] duration-300"
        />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span className="text-4xl leading-none font-semibold tracking-tight md:text-5xl">
          {n0(Math.abs(left))}
        </span>
        <span className="mt-1.5 text-sm text-muted-foreground md:text-base">
          kcal {over ? "over" : "left"}
        </span>
      </div>
    </div>
  );
}

function Bar({ label, used, target, color }: { label: string; used: number; target: number; color: string }) {
  const left = target - used;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2 text-sm md:text-base">
        <span>{label}</span>
        <span className="text-muted-foreground">
          <span className="font-medium text-foreground">{n0(used)}</span> / {n0(target)} g
        </span>
      </div>
      <div aria-hidden className="mt-1.5 h-2 overflow-hidden rounded-full bg-border md:mt-2 md:h-3">
        <div
          className="h-full rounded-full transition-[width] duration-300"
          style={{ width: `${target > 0 ? Math.min((used / target) * 100, 100) : 0}%`, background: color }}
        />
      </div>
      <p className="mt-1 text-xs text-muted-foreground md:text-sm">
        {Math.round(left) >= 0 ? `${n0(left)} g left` : `${n0(-left)} g over`}
      </p>
    </div>
  );
}

export function MacroSummary({ day }: { day: Day }) {
  const { consumed: c, target: t } = day;
  return (
    <Card>
      <div className="flex flex-col items-center gap-5 sm:flex-row sm:gap-8 md:gap-10">
        <div className="grid justify-items-center gap-2">
          <Ring used={c.kcal} target={t.kcal} />
          <p className="text-sm text-muted-foreground md:text-base">
            {n0(c.kcal)} of {n0(t.kcal)} eaten
          </p>
        </div>
        <div className="grid w-full flex-1 gap-3 md:gap-5">
          <Bar label="Protein" used={c.protein_g} target={t.protein_g} color="var(--protein)" />
          <Bar label="Carbs" used={c.carb_g} target={t.carb_g} color="var(--carbs)" />
          <Bar label="Fat" used={c.fat_g} target={t.fat_g} color="var(--fat)" />
        </div>
      </div>
      {day.adjustment_kcal !== 0 && (
        <p className="mt-4 border-t pt-3 text-sm text-muted-foreground">
          Today&apos;s target includes {signed(day.adjustment_kcal)} kcal from your recovery plan.
        </p>
      )}
    </Card>
  );
}
