"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, ApiError, type Me, type Profile, type ProfileIn } from "@/lib/api";
import { LB, n1, toDisplay, toKg, weightUnit, type Units } from "@/lib/format";
import { useAction, useMe, usePendingCount } from "@/lib/hooks";
import { forget } from "@/lib/offline";
import { cn } from "@/lib/utils";
import { PageHeader } from "./app-shell";
import { Button } from "./ui/button";
import { Card } from "./ui/card";
import { Field, Input, NumberInput, Select } from "./ui/field";
import { Segmented } from "./ui/segmented";

export function SetupScreen() {
  const me = useMe();
  const router = useRouter();
  const signedOut = me.error instanceof ApiError && me.error.status === 401;
  const done = Boolean(me.data?.profile);
  useEffect(() => {
    if (signedOut) router.replace("/login");
    else if (done) router.replace("/");
  }, [signedOut, done, router]);
  if (!me.data || done) return null;
  return (
    <main className="mx-auto w-full max-w-xl px-5 py-8">
      <h1 className="text-2xl font-semibold">Set your starting point</h1>
      <p className="mt-1 mb-6 text-muted-foreground">
        These give a first estimate. After about two weeks of logging, your own data takes over.
      </p>
      <ProfileForm />
    </main>
  );
}

export function SettingsScreen() {
  const me = useMe();
  const client = useQueryClient();
  const router = useRouter();
  const pending = usePendingCount();
  const signOut = useAction(() => api.post("/auth/logout"), []);
  if (!me.data?.profile) return null;
  return (
    <main className="px-4 md:px-6 xl:px-8">
      <PageHeader title="Settings" />
      <div className="grid gap-4">
        <Card>
          <ProfileForm profile={me.data.profile} />
        </Card>
        <Card className="flex flex-wrap items-center justify-between gap-3">
          <p className="min-w-0 truncate text-sm text-muted-foreground">{me.data.email}</p>
          <Button
            variant="secondary"
            disabled={signOut.isPending}
            onClick={() => {
              if (pending) {
                toast(
                  `${pending} unsynced ${pending === 1 ? "change" : "changes"} would be lost. Reconnect, then sign out.`,
                );
                return;
              }
              signOut.mutate(undefined, {
                onSuccess: async () => {
                  await forget(client);
                  router.replace("/login");
                },
              });
            }}
          >
            Sign out
          </Button>
        </Card>
      </div>
    </main>
  );
}

const GOALS = {
  cut: {
    label: "Lose fat",
    rates: [
      [-0.25, "Gentle"],
      [-0.5, "Steady"],
      [-0.75, "Fast"],
      [-1, "Maximum"],
    ],
  },
  maintain: { label: "Maintain", rates: [[0, "Hold weight"]] },
  lean_bulk: {
    label: "Build",
    rates: [
      [0.1, "Very lean"],
      [0.25, "Steady"],
      [0.5, "Fast"],
    ],
  },
} as const;
const ACTIVITY = {
  sedentary: "Sedentary, little exercise",
  light: "Light, 1–3 workouts a week",
  moderate: "Moderate, 3–5 workouts a week",
  high: "High, training most days",
} as const;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const text = (x: number | null | undefined, u: Units) => (x ? n1(toDisplay(x, u)).replaceAll(",", "") : "");

function ProfileForm({ profile: p }: { profile?: Profile }) {
  const client = useQueryClient();
  const setup = !p;
  const [units, setUnits] = useState<Units>(p?.units ?? "metric");
  const [sex, setSex] = useState<ProfileIn["sex"]>(p?.sex ?? "female");
  const [birth, setBirth] = useState(p?.birth_date ?? "");
  const [cm, setCm] = useState(p ? String(Math.round(p.height_cm)) : "");
  const [feet, setFeet] = useState(p ? String(Math.floor(Math.round(p.height_cm / 2.54) / 12)) : "");
  const [inches, setInches] = useState(p ? String(Math.round(p.height_cm / 2.54) % 12) : "");
  const [weight, setWeight] = useState("");
  const [goal, setGoal] = useState<ProfileIn["goal"]>(p?.goal ?? "cut");
  const [rate, setRate] = useState<number>(p?.target_rate_pct ?? -0.5);
  const [goalWeight, setGoalWeight] = useState(text(p?.goal_weight_kg, p?.units ?? "metric"));
  const [activity, setActivity] = useState<ProfileIn["activity"]>(p?.activity ?? "light");
  const [protein, setProtein] = useState(String(p?.protein_per_kg ?? 2));
  const [training, setTraining] = useState<number[]>(p?.training_days ?? []);

  const save = useAction((v: ProfileIn) => api.put<Me>("/me/profile", v), ["day", "trends", "checkin"]);
  const unit = weightUnit(units);
  const height = units === "metric" ? Number(cm) : (Number(feet) * 12 + Number(inches)) * 2.54;
  // A custom rate saved earlier keeps its place next to the presets.
  const presets: [number, string][] = GOALS[goal].rates.map(([r, l]) => [r, l]);
  const rates = presets.some(([r]) => r === rate)
    ? presets
    : [...presets, [rate, "Custom"] as [number, string]];

  const switchUnits = (next: Units) => {
    if (next === units) return;
    const convert = (v: string) =>
      v ? n1(next === "imperial" ? Number(v) * LB : Number(v) / LB).replaceAll(",", "") : "";
    if (height) {
      setCm(String(Math.round(height)));
      const total = Math.round(height / 2.54);
      setFeet(String(Math.floor(total / 12)));
      setInches(String(total % 12));
    }
    setWeight(convert(weight));
    setGoalWeight(convert(goalWeight));
    setUnits(next);
  };

  return (
    <form
      className={cn("grid gap-5", !setup && "lg:grid-cols-2 lg:gap-x-12")}
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(
          {
            sex,
            birth_date: birth,
            height_cm: Math.round(height * 10) / 10,
            activity,
            goal,
            target_rate_pct: rate,
            goal_weight_kg: goal !== "maintain" && goalWeight ? toKg(Number(goalWeight), units) : null,
            protein_per_kg: Number(protein),
            training_days: training,
            units,
            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
            weight_kg: setup ? toKg(Number(weight), units) : null,
          },
          {
            onSuccess: (me) => {
              client.setQueryData(["me"], me);
              if (!setup) toast.success("Saved");
            },
          },
        );
      }}
    >
      <div className="grid content-start gap-5">
        {!setup && <h2 className="hidden text-lg font-medium lg:block">About you</h2>}
        <Segmented
          label="Units"
          value={units}
          onChange={switchUnits}
          options={[
            { value: "metric", label: "kg, cm" },
            { value: "imperial", label: "lb, ft" },
          ]}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Sex" hint="Used by the energy formula.">
            {(id) => (
              <Select id={id} value={sex} onChange={(e) => setSex(e.target.value as ProfileIn["sex"])}>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </Select>
            )}
          </Field>
          <Field label="Date of birth">
            {(id) => (
              <Input id={id} type="date" required value={birth} onChange={(e) => setBirth(e.target.value)} />
            )}
          </Field>
          {units === "metric" ? (
            <Field label="Height">
              {(id) => <NumberInput id={id} required unit="cm" value={cm} onValue={setCm} />}
            </Field>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <Field label="Height">
                {(id) => <NumberInput id={id} required unit="ft" value={feet} onValue={setFeet} />}
              </Field>
              <Field label="Inches">
                {(id) => <NumberInput id={id} required unit="in" value={inches} onValue={setInches} />}
              </Field>
            </div>
          )}
          {setup && (
            <Field label="Current weight">
              {(id) => <NumberInput id={id} required unit={unit} value={weight} onValue={setWeight} />}
            </Field>
          )}
        </div>

        <Field label="Activity">
          {(id) => (
            <Select
              id={id}
              value={activity}
              onChange={(e) => setActivity(e.target.value as ProfileIn["activity"])}
            >
              {Object.entries(ACTIVITY).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <fieldset>
          <legend className="mb-1.5 text-sm text-muted-foreground">Training days</legend>
          <div className="grid grid-cols-4 gap-1.5 sm:grid-cols-7">
            {WEEKDAYS.map((d, i) => {
              const on = training.includes(i);
              return (
                <button
                  key={d}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setTraining(on ? training.filter((x) => x !== i) : [...training, i])}
                  className={cn(
                    "min-h-11 rounded-lg border text-sm",
                    on ? "border-primary-strong bg-primary-strong text-white" : "text-muted-foreground",
                  )}
                >
                  {d}
                </button>
              );
            })}
          </div>
        </fieldset>
      </div>
      <div className="grid content-start gap-5">
        {!setup && <h2 className="hidden text-lg font-medium lg:block">Your goal</h2>}
        <div className="grid gap-1.5">
          <span className="text-sm text-muted-foreground">Goal</span>
          <Segmented
            label="Goal"
            value={goal}
            onChange={(g) => {
              setGoal(g);
              setRate({ cut: -0.5, maintain: 0, lean_bulk: 0.25 }[g]);
            }}
            options={(Object.keys(GOALS) as (keyof typeof GOALS)[]).map((g) => ({
              value: g,
              label: GOALS[g].label,
            }))}
          />
        </div>
        {goal !== "maintain" && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Pace" hint="Share of your body weight.">
              {(id) => (
                <Select id={id} value={rate} onChange={(e) => setRate(Number(e.target.value))}>
                  {rates.map(([r, label]) => (
                    <option key={r} value={r}>
                      {label}, {Math.abs(r)}% a week
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Goal weight (optional)">
              {(id) => <NumberInput id={id} unit={unit} value={goalWeight} onValue={setGoalWeight} />}
            </Field>
          </div>
        )}
        <Field label="Protein target">
          {(id) => (
            <Select id={id} value={protein} onChange={(e) => setProtein(e.target.value)}>
              {[...new Set([1.2, 1.6, 2, 2.2, 2.6, Number(protein)])]
                .sort((a, b) => a - b)
                .map((x) => (
                  <option key={x} value={x}>
                    {units === "metric" ? `${x} g per kg` : `${(x / LB).toFixed(2)} g per lb`} of body weight
                  </option>
                ))}
            </Select>
          )}
        </Field>
      </div>
      <Button
        type="submit"
        size="lg"
        className={cn(!setup && "lg:col-span-2 lg:justify-self-end lg:px-10")}
        disabled={save.isPending || (setup && !Number(weight))}
      >
        {setup ? "See my targets" : "Save changes"}
      </Button>
    </form>
  );
}
