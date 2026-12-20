"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type Day, type RecoveryOption, type Strategy } from "@/lib/api";
import { dayName, fmtDate, n0, shortDate, signed, STRATEGY } from "@/lib/format";
import { useAction, useRecovery } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { Button } from "../ui/button";
import { Card, Skeleton } from "../ui/card";
import { Sheet } from "../ui/sheet";

const REFRESH = ["day", "recovery", "trends"];

export function RecoveryCard({ day, today }: { day: Day; today: string }) {
  const [open, setOpen] = useState(false);
  const when = dayName(day.date, today);
  const plan = day.active_plan;
  return (
    <Card className="flex flex-wrap items-center justify-between gap-3 border-over/25 bg-over/6">
      <div className="min-w-0 flex-1 basis-56">
        <h2 className="font-medium md:text-lg">
          {plan ? `${STRATEGY[plan].title} is on` : `${when} went ${n0(day.overshoot_kcal)} kcal over`}
        </h2>
        <p className="mt-0.5 text-sm text-muted-foreground md:text-base">
          {plan
            ? `Covering ${when === "Today" ? "today" : when}'s ${n0(day.overshoot_kcal)} kcal.`
            : "One day is easy to absorb. Pick how."}
        </p>
      </div>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        {plan ? "Change" : "See 3 options"}
      </Button>
      <Sheet
        open={open}
        onOpenChange={setOpen}
        title={`Balance out ${n0(day.overshoot_kcal)} kcal`}
        description="Nothing goes below your minimum intake. You can switch or cancel any time."
      >
        <Options date={day.date} onDone={() => setOpen(false)} />
      </Sheet>
    </Card>
  );
}

function Options({ date, onDone }: { date: string; onDone: () => void }) {
  const recovery = useRecovery(date, true);
  const [choice, setChoice] = useState<Strategy | null>(null);
  const apply = useAction((strategy: Strategy) => api.post("/recovery", { date, strategy }), REFRESH);
  const cancel = useAction(() => api.delete(`/recovery/${date}`), REFRESH);
  if (!recovery.data)
    return recovery.isError ? (
      <p className="text-muted-foreground">Couldn&apos;t load your options. Check your connection.</p>
    ) : (
      <Skeleton className="h-72 bg-raised" />
    );

  const { options, active } = recovery.data;
  const selected = choice ?? active ?? options.find((o) => o.available)?.strategy ?? null;
  return (
    <div className="grid gap-3">
      <div role="radiogroup" aria-label="Recovery options" className="grid gap-2">
        {options.map((o) => (
          <Option
            key={o.strategy}
            option={o}
            selected={selected === o.strategy}
            onSelect={() => setChoice(o.strategy)}
          />
        ))}
      </div>
      <Button
        size="lg"
        disabled={!selected || selected === active || apply.isPending}
        onClick={() =>
          selected &&
          apply.mutate(selected, {
            onSuccess: () => {
              toast.success(`${STRATEGY[selected].title} is on`);
              onDone();
            },
          })
        }
      >
        {selected && selected === active
          ? "Already on"
          : selected
            ? `Use ${STRATEGY[selected].title.toLowerCase()}`
            : "No option available"}
      </Button>
      {active && (
        <Button
          variant="ghost"
          disabled={cancel.isPending}
          onClick={() => cancel.mutate(undefined, { onSuccess: onDone })}
        >
          Cancel the plan
        </Button>
      )}
    </div>
  );
}

function Option({
  option: o,
  selected,
  onSelect,
}: {
  option: RecoveryOption;
  selected: boolean;
  onSelect: () => void;
}) {
  const changed = o.days.filter((d) => Math.round(d.delta_kcal) !== 0);
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      disabled={!o.available}
      onClick={onSelect}
      className={cn(
        "grid gap-2 rounded-2xl border p-3.5 text-left transition-colors disabled:opacity-55",
        selected ? "border-primary bg-primary/10" : "hover:bg-raised",
      )}
    >
      <span>
        <span className="block font-medium">{STRATEGY[o.strategy].title}</span>
        <span className="block text-sm text-muted-foreground">{o.reason ?? STRATEGY[o.strategy].blurb}</span>
      </span>
      {o.available && changed.length > 0 && (
        <span className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {changed.map((d) => (
            <span key={d.date}>
              <span className="text-muted-foreground">{fmtDate(d.date, { weekday: "short" })}</span>{" "}
              {n0(d.new_kcal)} <span className="text-muted-foreground">({signed(d.delta_kcal)})</span>
            </span>
          ))}
        </span>
      )}
      {o.available && (o.residual_kcal > 0 || o.goal_date_after) && (
        <span className="text-sm text-muted-foreground">
          {o.residual_kcal > 0 && o.recovered_kcal > 0 && `${n0(o.residual_kcal)} kcal is left to absorb. `}
          {o.goal_date_after &&
            (o.goal_date_after === o.goal_date_before
              ? `Goal date stays ${shortDate(o.goal_date_after)}.`
              : `Goal date moves ${o.goal_date_before ? `from ${shortDate(o.goal_date_before)} ` : ""}to ${shortDate(o.goal_date_after)}.`)}
        </span>
      )}
    </button>
  );
}
