"use client";

import { n1, signed, toDisplay, weightUnit } from "@/lib/format";
import { useTrends, useUnits } from "@/lib/hooks";
import { WeightChart } from "../trends/charts";
import { Card, Skeleton } from "../ui/card";
import { WeighInButton } from "./weigh-in";

export function WeightCard({ today }: { today: string }) {
  const units = useUnits();
  const unit = weightUnit(units);
  const { data, isLoading } = useTrends(30);
  if (isLoading) return <Skeleton className="h-64" />;
  const s = data?.summary;
  const points = data?.weight ?? [];
  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm text-muted-foreground md:text-base">Trend weight</h2>
          <p className="mt-1 leading-snug font-medium md:text-xl">
            {s?.trend_kg ? `${n1(toDisplay(s.trend_kg, units))} ${unit}` : "No weigh-ins yet"}
          </p>
          {s?.weekly_change_kg != null && (
            <p className="mt-1 text-xs text-muted-foreground md:text-sm">
              {signed(toDisplay(s.weekly_change_kg, units), (x) => x.toFixed(2))} {unit} a week
            </p>
          )}
        </div>
        <WeighInButton date={today} />
      </div>
      {points.length > 1 ? (
        <div className="md:min-h-0 md:flex-1">
          <WeightChart points={points} goalKg={null} units={units} compact />
        </div>
      ) : (
        <p className="text-sm text-muted-foreground md:text-base">
          Weigh in a few times a week and your trend shows up here.
        </p>
      )}
    </Card>
  );
}
