"use client";

import type { ReactNode } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Trends } from "@/lib/api";
import { fmtDate, n0, n1, shortDate, toDisplay, weightUnit, type Units } from "@/lib/format";

const axis = {
  stroke: "var(--border)",
  tick: { fill: "var(--muted-foreground)", fontSize: "0.75rem" },
  tickLine: false,
};
const dot = { r: 4, fill: "#71717a", stroke: "var(--card)", strokeWidth: 2 };
const activeDot = { r: 5, stroke: "var(--card)", strokeWidth: 2 };
const line = {
  type: "monotone" as const,
  stroke: "var(--primary)",
  strokeWidth: 2,
  dot: false as const,
  isAnimationActive: false,
  zIndex: 700,
}; // above the dots

type Row = { key: "line" | "dot" | "band"; label: string; value: string };

function Key({ kind }: { kind: Row["key"] }) {
  if (kind === "dot") return <span aria-hidden className="mx-1 size-2 rounded-full bg-zinc-500" />;
  if (kind === "band") return <span aria-hidden className="h-2.5 w-4 rounded-sm bg-primary/20" />;
  return <span aria-hidden className="h-0.5 w-4 rounded bg-primary" />;
}

function Legend({ items }: { items: [Row["key"], string][] }) {
  return (
    <ul className="mb-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground md:text-sm">
      {items.map(([kind, label]) => (
        <li key={label} className="flex items-center gap-2">
          <Key kind={kind} /> {label}
        </li>
      ))}
    </ul>
  );
}

function Tip({ date, rows }: { date: string; rows: Row[] }) {
  return (
    <div className="rounded-lg border border-input bg-raised px-3 py-2 text-sm">
      <p className="mb-1 text-xs text-muted-foreground">
        {fmtDate(date, { weekday: "short", month: "short", day: "numeric" })}
      </p>
      {rows.map((r) => (
        <p key={r.label} className="flex items-center gap-2">
          <Key kind={r.key} />
          <span className="font-medium">{r.value}</span>
          <span className="text-muted-foreground">{r.label}</span>
        </p>
      ))}
    </div>
  );
}

function Frame({ label, children, table }: { label: string; children: ReactNode; table?: ReactNode }) {
  if (!table) {
    return (
      <div role="img" aria-label={label} className="h-36 md:h-full md:min-h-36">
        <ResponsiveContainer width="100%" height="100%">
          {children}
        </ResponsiveContainer>
      </div>
    );
  }
  return (
    <>
      <div role="img" aria-label={label} className="h-60 md:h-[clamp(17rem,36vh,32rem)]">
        <ResponsiveContainer width="100%" height="100%">
          {children}
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-sm">
        <summary className="inline-flex min-h-11 items-center text-muted-foreground hover:text-foreground">
          Show as table
        </summary>
        <div className="max-h-72 overflow-auto rounded-lg border">{table}</div>
      </details>
    </>
  );
}

function Table({ head, rows }: { head: string[]; rows: (string | null)[][] }) {
  return (
    <table className="w-full text-right">
      <thead className="sticky top-0 bg-raised text-muted-foreground">
        <tr>
          {head.map((h) => (
            <th key={h} scope="col" className="px-3 py-2 font-normal first:text-left">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r[0]} className="border-t">
            {r.map((v, i) => (
              <td key={i} className="px-3 py-1.5 first:text-left">
                {v ?? "–"}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const grid = <CartesianGrid vertical={false} stroke="var(--border)" />;
const margin = { top: 8, right: 8, bottom: 0, left: 0 };
const cursor = { stroke: "var(--input)", strokeWidth: 1 };

export function WeightChart({
  points,
  goalKg,
  units,
  compact,
}: {
  points: Trends["weight"];
  goalKg: number | null;
  units: Units;
  compact?: boolean; // the Today card: no legend or table, Trends has both
}) {
  const unit = weightUnit(units);
  const data = points.map((p) => ({
    date: p.date,
    trend: toDisplay(p.trend_kg, units),
    raw: p.raw_kg === null ? null : toDisplay(p.raw_kg, units),
  }));
  const all = data.flatMap((d) => (d.raw === null ? [d.trend] : [d.trend, d.raw]));
  const low = Math.floor(Math.min(...all));
  const high = Math.ceil(Math.max(...all));
  const goal = goalKg === null ? null : toDisplay(goalKg, units);
  const goalFits = goal !== null && goal >= low - (high - low) / 2 && goal <= high + (high - low) / 2;
  const domain: [number, number] = goalFits
    ? [Math.min(low, Math.floor(goal)), Math.max(high, Math.ceil(goal))]
    : [low, high];
  return (
    <>
      {!compact && (
        <Legend
          items={[
            ["line", "Trend weight"],
            ["dot", "Scale weight"],
          ]}
        />
      )}
      <Frame
        label={`Weight trend from ${n1(data[0].trend)} to ${n1(data[data.length - 1].trend)} ${unit}`}
        table={
          compact ? undefined : (
            <Table
              head={["Date", `Scale (${unit})`, `Trend (${unit})`]}
              rows={[...data]
                .reverse()
                .map((d) => [shortDate(d.date), d.raw === null ? null : n1(d.raw), n1(d.trend)])}
            />
          )
        }
      >
        <ComposedChart data={data} margin={margin}>
          {grid}
          <XAxis dataKey="date" {...axis} tickFormatter={shortDate} minTickGap={48} />
          <YAxis
            {...axis}
            axisLine={false}
            width="auto"
            domain={domain}
            allowDecimals={false}
            tickCount={5}
          />
          <Tooltip
            cursor={cursor}
            isAnimationActive={false}
            content={({ active, payload }) => {
              const d = payload?.[0]?.payload as (typeof data)[number] | undefined;
              if (!active || !d) return null;
              const rows: Row[] = [{ key: "line", label: "trend", value: `${n1(d.trend)} ${unit}` }];
              if (d.raw !== null) rows.push({ key: "dot", label: "scale", value: `${n1(d.raw)} ${unit}` });
              return <Tip date={d.date} rows={rows} />;
            }}
          />
          {goalFits && (
            <ReferenceLine
              y={goal}
              stroke="var(--muted-foreground)"
              strokeWidth={1.5}
              strokeDasharray="4 4"
              label={{
                value: `Goal ${n1(goal)}`,
                position: "insideBottomRight",
                fill: "var(--muted-foreground)",
                fontSize: "0.75rem",
              }}
            />
          )}
          <Line
            dataKey="raw"
            stroke="none"
            dot={dot}
            activeDot={{ ...activeDot, fill: "#a1a1aa" }}
            isAnimationActive={false}
          />
          <Line dataKey="trend" {...line} activeDot={activeDot} />
        </ComposedChart>
      </Frame>
    </>
  );
}

export function TdeeChart({ points }: { points: Trends["tdee"] }) {
  const data = points.map((p) => ({ ...p, range: [p.low_kcal, p.high_kcal] }));
  const all = data.flatMap((d) => [
    d.low_kcal,
    d.high_kcal,
    ...(d.intake_kcal === null ? [] : [d.intake_kcal]),
  ]);
  const step = 500;
  const domain: [number, number] = [
    Math.floor(Math.min(...all) / step) * step,
    Math.ceil(Math.max(...all) / step) * step,
  ];
  const ticks = Array.from({ length: (domain[1] - domain[0]) / step + 1 }, (_, i) => domain[0] + i * step);
  return (
    <>
      <Legend
        items={[
          ["line", "Expenditure"],
          ["band", "Likely range"],
          ["dot", "Intake"],
        ]}
      />
      <Frame
        label={`Estimated daily expenditure, now ${n0(data[data.length - 1].tdee_kcal)} kcal`}
        table={
          <Table
            head={["Date", "Expenditure", "Range", "Intake"]}
            rows={[...data]
              .reverse()
              .map((d) => [
                shortDate(d.date),
                n0(d.tdee_kcal),
                `${n0(d.low_kcal)}–${n0(d.high_kcal)}`,
                d.intake_kcal === null ? null : n0(d.intake_kcal),
              ])}
          />
        }
      >
        <ComposedChart data={data} margin={margin}>
          {grid}
          <XAxis dataKey="date" {...axis} tickFormatter={shortDate} minTickGap={48} />
          <YAxis {...axis} axisLine={false} width="auto" domain={domain} ticks={ticks} tickFormatter={n0} />
          <Tooltip
            cursor={cursor}
            isAnimationActive={false}
            content={({ active, payload }) => {
              const d = payload?.[0]?.payload as (typeof data)[number] | undefined;
              if (!active || !d) return null;
              const rows: Row[] = [
                { key: "line", label: "expenditure", value: `${n0(d.tdee_kcal)} kcal` },
                { key: "band", label: "likely range", value: `${n0(d.low_kcal)}–${n0(d.high_kcal)}` },
              ];
              if (d.intake_kcal !== null)
                rows.push({ key: "dot", label: "intake", value: `${n0(d.intake_kcal)} kcal` });
              return <Tip date={d.date} rows={rows} />;
            }}
          />
          <Area
            dataKey="range"
            type="monotone"
            stroke="none"
            fill="var(--primary)"
            fillOpacity={0.16}
            activeDot={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="intake_kcal"
            stroke="none"
            dot={dot}
            activeDot={{ ...activeDot, fill: "#a1a1aa" }}
            isAnimationActive={false}
          />
          <Line dataKey="tdee_kcal" {...line} activeDot={activeDot} />
        </ComposedChart>
      </Frame>
    </>
  );
}
