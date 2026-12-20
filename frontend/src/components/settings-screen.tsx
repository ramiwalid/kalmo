"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  CircleUser,
  Pill,
  SlidersHorizontal,
  Target,
  User,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { api, ApiError, type Me, type Profile, type ProfileIn, type TargetsIn } from "@/lib/api";
import { LB, n0, n1, toDisplay, toKg, weightUnit, type Units } from "@/lib/format";
import {
  useAction,
  useDay,
  useIsDesktop,
  useMe,
  usePendingCount,
  useSupplements,
  useToday,
} from "@/lib/hooks";
import { forget } from "@/lib/offline";
import { cn } from "@/lib/utils";
import { PageHeader } from "./app-shell";
import { SupplementManager } from "./supplements";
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
        These give a first estimate. After about two weeks of logging, your own data takes over. You can also
        type in your own targets later, in Settings.
      </p>
      <ProfileForm />
    </main>
  );
}

// --- the menu ----------------------------------------------------------------------------------

type SectionId = "targets" | "profile" | "tracking" | "supplements" | "account";
type Section = { id: SectionId; title: string; icon: LucideIcon; tone: string };

const SECTIONS: Section[] = [
  { id: "targets", title: "Targets", icon: Target, tone: "bg-primary/15 text-primary" },
  { id: "tracking", title: "Tracking", icon: SlidersHorizontal, tone: "bg-carbs/15 text-carbs" },
  { id: "supplements", title: "Supplements", icon: Pill, tone: "bg-teal-400/15 text-teal-300" },
  { id: "profile", title: "Profile", icon: User, tone: "bg-fat/15 text-fat" },
  { id: "account", title: "Account", icon: CircleUser, tone: "bg-zinc-400/15 text-zinc-300" },
];

/** A menu of sections. Phones open one at a time; wider screens show the menu beside it. */
export function SettingsScreen() {
  const me = useMe();
  const params = useSearchParams();
  const desktop = useIsDesktop();
  const asked = SECTIONS.find((s) => s.id === params.get("s"));
  const open = asked ?? (desktop ? SECTIONS[0] : null);
  const profile = me.data?.profile;
  if (!me.data || !profile) return null;

  return (
    <main className="px-4 md:px-6 xl:px-8">
      {open && !desktop ? (
        <header className="flex min-h-16 items-center gap-1">
          <Button variant="ghost" size="icon" asChild className="-ml-3">
            <Link href="/settings" aria-label="Back to settings">
              <ChevronLeft className="!size-6" />
            </Link>
          </Button>
          <h1 className="text-2xl font-bold tracking-tight">{open.title}</h1>
        </header>
      ) : (
        <PageHeader title="Settings" />
      )}
      <div className="grid items-start gap-6 md:grid-cols-[16rem_minmax(0,1fr)] lg:grid-cols-[18rem_minmax(0,46rem)]">
        {(desktop || !open) && <Menu current={open?.id} me={me.data} profile={profile} />}
        {open && (
          <div className="grid min-w-0 gap-4">
            {desktop && <h2 className="text-xl font-semibold">{open.title}</h2>}
            <SectionBody id={open.id} me={me.data} profile={profile} />
          </div>
        )}
      </div>
    </main>
  );
}

function Menu({ current, me, profile }: { current?: SectionId; me: Me; profile: Profile }) {
  const today = useToday();
  const day = useDay(today);
  const supplements = useSupplements(today);
  const count = supplements.data?.length ?? 0;
  const kcal = day.data ? `${n0(day.data.base_kcal)} kcal` : "";
  const summary: Record<SectionId, string> = {
    targets: [profile.target_mode === "custom" ? "Your own numbers" : "Calculated for your goal", kcal]
      .filter(Boolean)
      .join(" · "),
    tracking: `${profile.net_carbs ? "Net carbs" : "Total carbs"} · ${profile.units === "metric" ? "kg, cm" : "lb, ft"}`,
    supplements: count ? `${count} daily` : "None yet",
    profile: "Height, age and activity",
    account: me.email,
  };
  return (
    <nav aria-label="Settings" className="overflow-hidden rounded-2xl border bg-card md:sticky md:top-6">
      <ul className="divide-y">
        {SECTIONS.map(({ id, title, icon: Icon, tone }) => (
          <li key={id}>
            <Link
              href={`/settings?s=${id}`}
              replace={Boolean(current)}
              aria-current={current === id ? "page" : undefined}
              className={cn(
                "flex min-h-16 items-center gap-3 px-4 py-2.5 transition-colors hover:bg-raised active:bg-raised",
                current === id && "bg-raised",
              )}
            >
              <span className={cn("grid size-9 shrink-0 place-items-center rounded-xl", tone)}>
                <Icon className="size-[1.125rem]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{title}</span>
                <span className="block truncate text-sm text-muted-foreground">{summary[id]}</span>
              </span>
              <ChevronRight className="size-4 shrink-0 text-muted-foreground md:hidden" />
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function SectionBody({ id, me, profile }: { id: SectionId; me: Me; profile: Profile }) {
  const today = useToday();
  switch (id) {
    case "targets":
      return <TargetsSection profile={profile} />;
    case "tracking":
      return <TrackingSection profile={profile} />;
    case "supplements":
      return <Card>{today && <SupplementManager today={today} />}</Card>;
    case "profile":
      return (
        <Card>
          <ProfileForm profile={profile} part="body" />
        </Card>
      );
    case "account":
      return <AccountSection email={me.email} />;
  }
}

// --- sections ----------------------------------------------------------------------------------

/** The profile as a full update, with some fields changed. */
function profileIn(p: Profile, change: Partial<ProfileIn> = {}): ProfileIn {
  return {
    sex: p.sex,
    birth_date: p.birth_date,
    height_cm: p.height_cm,
    activity: p.activity,
    goal: p.goal,
    target_rate_pct: p.target_rate_pct,
    goal_weight_kg: p.goal_weight_kg,
    protein_per_kg: p.protein_per_kg,
    training_days: p.training_days,
    units: p.units,
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || p.timezone,
    weight_kg: null,
    ...change,
  };
}

function TargetsSection({ profile }: { profile: Profile }) {
  const [mode, setMode] = useState(profile.target_mode);
  return (
    <>
      <Card className="grid gap-4">
        <Segmented
          label="How targets are set"
          value={mode}
          onChange={setMode}
          options={[
            { value: "auto", label: "Calculated" },
            { value: "custom", label: "My own numbers" },
          ]}
        />
        <p className="text-sm text-pretty text-muted-foreground">
          {mode === "auto"
            ? "Worked out from your profile and goal. Once a week Kalmo may suggest a small change from your weight trend, and nothing changes unless you accept it."
            : "Type in the protein, carbs and fat you want, and calories follow from them. They stay exactly as set, every day, until you change them."}{" "}
          Targets never move with your steps or workouts.
        </p>
        {mode === "custom" ? (
          <CustomTargets profile={profile} />
        ) : profile.target_mode === "custom" ? (
          <UseCalculated />
        ) : null}
      </Card>
      {mode === "auto" && profile.target_mode === "auto" && (
        <Card>
          <ProfileForm profile={profile} part="goal" />
        </Card>
      )}
    </>
  );
}

function useSaveTargets() {
  const client = useQueryClient();
  return useAction(
    async (v: TargetsIn) => {
      const me = await api.put<Me>("/me/targets", v);
      client.setQueryData(["me"], me);
      return me;
    },
    ["day", "checkin", "trends"],
  );
}

function UseCalculated() {
  const save = useSaveTargets();
  return (
    <Button
      size="lg"
      disabled={save.isPending}
      onClick={() =>
        save.mutate({ mode: "auto" }, { onSuccess: () => toast.success("Targets calculated from your goal") })
      }
    >
      Switch to calculated targets
    </Button>
  );
}

const PER_GRAM = { protein_g: 4, carb_g: 4, fat_g: 9 } as const;

function CustomTargets({ profile }: { profile: Profile }) {
  const today = useToday();
  const day = useDay(today);
  const save = useSaveTargets();
  const [v, setV] = useState<Record<keyof typeof PER_GRAM, string> | null>(null);
  // Start from today's target, whichever way it was set.
  const t = day.data?.target;
  const whole = (x: number) => String(Math.round(x));
  const values =
    v ?? (t ? { protein_g: whole(t.protein_g), carb_g: whole(t.carb_g), fat_g: whole(t.fat_g) } : null);
  if (!values) return null;

  const grams = Object.fromEntries(Object.entries(values).map(([k, x]) => [k, Number(x) || 0])) as Record<
    keyof typeof PER_GRAM,
    number
  >;
  const kcal = (Object.keys(PER_GRAM) as (keyof typeof PER_GRAM)[]).reduce(
    (sum, k) => sum + grams[k] * PER_GRAM[k],
    0,
  );
  const share = (k: keyof typeof PER_GRAM) => (kcal ? Math.round((grams[k] * PER_GRAM[k] * 100) / kcal) : 0);
  const valid = kcal >= 800 && kcal <= 8000;
  const field = (k: keyof typeof PER_GRAM, label: string, color: string) => (
    <Field label={label}>
      {(id) => (
        <div className="grid gap-1">
          <NumberInput
            id={id}
            unit="g"
            value={values[k]}
            onValue={(x) => setV({ ...values, [k]: x })}
            onFocus={(e) => e.target.select()}
            className="text-lg font-semibold tabular-nums"
          />
          <span className="text-xs text-muted-foreground tabular-nums">
            <span aria-hidden className={cn("mr-1.5 inline-block size-1.5 rounded-full", color)} />
            {share(k)}% of calories
          </span>
        </div>
      )}
    </Field>
  );

  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        save.mutate(
          { mode: "custom", ...grams },
          {
            onSuccess: () => {
              setV(null);
              toast.success(`Target set: ${n0(kcal)} kcal a day`);
            },
          },
        );
      }}
    >
      <div className="grid grid-cols-3 gap-3">
        {field("protein_g", "Protein", "bg-protein")}
        {field("carb_g", profile.net_carbs ? "Net carbs" : "Carbs", "bg-carbs")}
        {field("fat_g", "Fat", "bg-fat")}
      </div>
      <div className="flex items-baseline justify-between rounded-2xl border bg-background/60 px-4 py-3">
        <span className="text-sm text-muted-foreground">Calories, from the macros</span>
        <span className="text-2xl font-semibold tabular-nums">
          {n0(kcal)} <span className="text-sm font-normal text-muted-foreground">kcal</span>
        </span>
      </div>
      {!valid && kcal > 0 && <p className="text-sm text-over">Aim for between 800 and 8,000 kcal a day.</p>}
      <Button type="submit" size="lg" disabled={!valid || save.isPending}>
        {profile.target_mode === "custom" ? "Save targets" : "Use these targets"}
      </Button>
    </form>
  );
}

function Switch({
  checked,
  onChange,
  label,
  description,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  description: ReactNode;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="flex w-full items-center gap-4 text-left disabled:opacity-60"
    >
      <span className="min-w-0 flex-1">
        <span className="block font-medium">{label}</span>
        <span className="mt-0.5 block text-sm text-pretty text-muted-foreground">{description}</span>
      </span>
      <span
        aria-hidden
        className={cn(
          "relative h-7 w-12 shrink-0 rounded-full transition-colors",
          checked ? "bg-primary-strong" : "bg-input",
        )}
      >
        <span
          className={cn(
            "absolute top-0.5 left-0.5 size-6 rounded-full bg-white shadow transition-transform",
            checked && "translate-x-5",
          )}
        />
      </span>
    </button>
  );
}

function TrackingSection({ profile }: { profile: Profile }) {
  const client = useQueryClient();
  const refresh = ["day", "insights"];
  const net = useAction(async (on: boolean) => {
    const me = await api.patch<Me>("/me/preferences", { net_carbs: on });
    client.setQueryData(["me"], me);
  }, refresh);
  const units = useAction(async (u: Units) => {
    const me = await api.put<Me>("/me/profile", profileIn(profile, { units: u }));
    client.setQueryData(["me"], me);
  }, []);
  return (
    <Card className="grid gap-6">
      <Switch
        label="Count net carbs"
        description="Carbs minus fiber, for foods whose labels list fiber. Your carb target stays the same number."
        checked={profile.net_carbs}
        disabled={net.isPending}
        onChange={(on) =>
          net.mutate(on, {
            onSuccess: () => toast.success(on ? "Counting net carbs" : "Counting total carbs"),
          })
        }
      />
      <div className="grid gap-1.5 border-t pt-5">
        <span className="font-medium">Units</span>
        <Segmented
          label="Units"
          value={profile.units}
          onChange={(u) => units.mutate(u)}
          options={[
            { value: "metric", label: "kg, cm" },
            { value: "imperial", label: "lb, ft" },
          ]}
        />
      </div>
    </Card>
  );
}

function AccountSection({ email }: { email: string }) {
  const client = useQueryClient();
  const router = useRouter();
  const pending = usePendingCount();
  const signOut = useAction(() => api.post("/auth/logout"), []);
  return (
    <Card className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0">
        <p className="text-sm text-muted-foreground">Signed in as</p>
        <p className="truncate font-medium">{email}</p>
      </div>
      <Button
        variant="secondary"
        disabled={signOut.isPending}
        onClick={() => {
          if (pending) {
            toast(
              `${pending} unsynced ${pending === 1 ? "change" : "changes"} would be lost. Reconnect, then log out.`,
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
        Log out
      </Button>
    </Card>
  );
}

// --- the profile form ----------------------------------------------------------------------------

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

/**
 * The whole profile at sign-up; in Settings, one part of it: "body" (Profile) or "goal" (the
 * goal behind calculated targets). Saving sends every field, unchanged ones as they were.
 */
function ProfileForm({ profile: p, part }: { profile?: Profile; part?: "body" | "goal" }) {
  const client = useQueryClient();
  const setup = !p;
  const show = (x: "body" | "goal") => !part || part === x;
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
      className={cn("grid gap-5", setup ? "" : "max-w-2xl")}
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
      {setup && (
        <Segmented
          label="Units"
          value={units}
          onChange={switchUnits}
          options={[
            { value: "metric", label: "kg, cm" },
            { value: "imperial", label: "lb, ft" },
          ]}
        />
      )}
      {show("body") && (
        <>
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
                <Input
                  id={id}
                  type="date"
                  required
                  value={birth}
                  onChange={(e) => setBirth(e.target.value)}
                />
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
          <Field label="Activity" hint="Only for the first estimate of what you burn. Your logs take over.">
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
        </>
      )}
      {show("goal") && (
        <>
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
                      {units === "metric" ? `${x} g per kg` : `${(x / LB).toFixed(2)} g per lb`} of body
                      weight
                    </option>
                  ))}
              </Select>
            )}
          </Field>
          <fieldset>
            <legend className="mb-1.5 text-sm text-muted-foreground">Training days (optional)</legend>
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
            <p className="mt-1.5 text-xs text-muted-foreground">
              Targets are the same every day. These only matter if you go over and pick “Rest-day pull”, which
              trims rest days and leaves training days alone.
            </p>
          </fieldset>
        </>
      )}
      <Button
        type="submit"
        size="lg"
        className={cn(!setup && "sm:justify-self-end sm:px-10")}
        disabled={save.isPending || (setup && !Number(weight))}
      >
        {setup ? "See my targets" : "Save changes"}
      </Button>
    </form>
  );
}
