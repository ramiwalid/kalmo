"use client";

import { useState } from "react";
import type { Trends } from "@/lib/api";
import { fmtDate, n0, n1, signed, toDisplay, weightUnit } from "@/lib/format";
import { useInsights, useToday, useTrends, useUnits } from "@/lib/hooks";
import { PageHeader } from "../app-shell";
import { CheckInCard } from "../today/check-in-card";
import { WeighInButton } from "../today/weigh-in";
import { Button } from "../ui/button";
import { Card, Skeleton } from "../ui/card";
import { Segmented } from "../ui/segmented";
import { TdeeChart, WeightChart } from "./charts";

const RANGES = [
  { value: 30, label: "30 days" },
  { value: 90, label: "90 days" },
  { value: 365, label: "1 year" },
];

export function TrendsScreen() {
  const today = useToday();
  const units = useUnits();
  const [days, setDays] = useState(30);
  const trends = useTrends(days);

  return (
    <main className="px-4 md:px-6 xl:px-8">
      <PageHeader title="Trends">{today && <WeighInButton date={today} />}</PageHeader>
      <div className="grid grid-cols-1 gap-4 md:gap-5">
        <Segmented
          label="Time range"
          options={RANGES}
          value={days}
          onChange={setDays}
          className="md:max-w-sm"
        />
        {trends.data ? (
          <>
            <Summary s={trends.data.summary} />
            <CheckInCard />
            <div className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-2">
              <Card>
                <h2 className="mb-3 font-medium md:text-lg">Weight ({weightUnit(units)})</h2>
                {trends.data.weight.length > 1 ? (
                  <WeightChart
                    points={trends.data.weight}
                    goalKg={trends.data.summary.goal_kg}
                    units={units}
                  />
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Log your weight on two or more days to see a trend.
                  </p>
                )}
              </Card>
              <Card>
                <h2 className="mb-3 font-medium md:text-lg">Daily expenditure (kcal)</h2>
                {trends.data.tdee.length > 1 ? (
                  <TdeeChart points={trends.data.tdee} />
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Your own estimate appears after about two weeks of food and weight logs. Until then your
                    target uses a standard formula.
                  </p>
                )}
              </Card>
            </div>
            <Insights />
          </>
        ) : trends.isError ? (
          <Card className="grid justify-items-start gap-3">
            <p className="text-muted-foreground">Couldn&apos;t load your trends.</p>
            <Button variant="secondary" onClick={() => trends.refetch()}>
              Try again
            </Button>
          </Card>
        ) : (
          <>
            <Skeleton className="h-24" />
            <Skeleton className="h-80" />
          </>
        )}
      </div>
    </main>
  );
}

function Summary({ s }: { s: Trends["summary"] }) {
  const units = useUnits();
  const unit = weightUnit(units);
  const learning = s.tdee_status === "calibrating";
  const left = [
    s.logged_days < s.logged_days_needed && `${s.logged_days_needed - s.logged_days} more logged days`,
    s.weigh_ins < s.weigh_ins_needed && `${s.weigh_ins_needed - s.weigh_ins} more weigh-ins`,
  ].filter(Boolean);
  const tiles: [string, string, string][] = [
    [
      "Trend weight",
      s.trend_kg === null ? "–" : `${n1(toDisplay(s.trend_kg, units))} ${unit}`,
      s.goal_kg ? `Goal ${n1(toDisplay(s.goal_kg, units))} ${unit}` : "No goal weight set",
    ],
    [
      "Weekly change",
      s.weekly_change_kg === null
        ? "–"
        : `${signed(toDisplay(s.weekly_change_kg, units), (x) => x.toFixed(2))} ${unit}`,
      s.weekly_change_pct === null
        ? "Needs more weigh-ins"
        : `${signed(s.weekly_change_pct, (x) => x.toFixed(2))}%, plan is ${signed(s.target_rate_pct, (x) => x.toFixed(2))}%`,
    ],
    [
      "Expenditure",
      `${n0(s.tdee_kcal)} kcal`,
      learning
        ? `Formula estimate. Needs ${left.join(" and ") || "a little more data"}`
        : `Give or take ${n0(s.tdee_margin_kcal)}`,
    ],
    [
      "Goal date",
      s.goal_date ? fmtDate(s.goal_date, { month: "short", day: "numeric", year: "numeric" }) : "–",
      s.goal_date
        ? learning
          ? "At your planned pace"
          : "At your current pace"
        : "Shown once your pace is clear",
    ],
  ];
  return (
    <dl className="grid grid-cols-2 overflow-hidden rounded-xl border bg-card lg:grid-cols-4">
      {tiles.map(([label, value, note]) => (
        <div key={label} className="-mt-px -ml-px border-t border-l p-4 md:p-6">
          <dt className="text-sm text-muted-foreground md:text-base">{label}</dt>
          <dd className="mt-1 text-xl font-semibold tracking-tight md:text-3xl">{value}</dd>
          <dd className="mt-1 text-xs text-muted-foreground md:text-sm">{note}</dd>
        </div>
      ))}
    </dl>
  );
}

function Insights() {
  const { data } = useInsights();
  if (!data) return null;
  const missing = data.days_needed - data.logged_days;
  return (
    <Card>
      <h2 className="font-medium md:text-lg">Patterns</h2>
      {data.insights.length === 0 ? (
        <p className="mt-1 text-sm text-muted-foreground">
          {missing > 0
            ? `Log ${missing} more ${missing === 1 ? "day" : "days"} and your eating patterns show up here.`
            : "No strong pattern in the last four weeks."}
        </p>
      ) : (
        <ul className="mt-2 divide-y">
          {data.insights.map((i) => (
            <li key={i.kind} className="grid gap-1 py-3 last:pb-0">
              <h3 className="text-[0.9375rem] font-medium md:text-base">{i.title}</h3>
              <p className="max-w-prose text-sm text-muted-foreground md:text-base">{i.detail}</p>
              <p className="max-w-prose text-sm md:text-base">{i.action}</p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
