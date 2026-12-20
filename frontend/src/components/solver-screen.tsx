"use client";

import { Check, Lock, LockOpen, Plus, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { api, type Food, type PantryItem, type SolveIn, type Solution } from "@/lib/api";
import { carbLabel, carbsOf, foodName, mealNow, n0 } from "@/lib/format";
import { useAction, useDay, useLogFoods, useNetCarbs, usePantry, useToday } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { PageHeader } from "./app-shell";
import { FoodSearch } from "./log/food-search";
import { MacroLine } from "./log/portion-form";
import { Button } from "./ui/button";
import { Card, Skeleton } from "./ui/card";
import { Field, NumberInput } from "./ui/field";
import { Segmented } from "./ui/segmented";
import { Sheet } from "./ui/sheet";

const MAX = 12;

export function SolverScreen() {
  const today = useToday();
  const day = useDay(today);
  const pantry = usePantry();
  const net = useNetCarbs();
  const [chosen, setChosen] = useState<number[]>([]);
  const [required, setRequired] = useState<number[]>([]);
  const [mode, setMode] = useState<"left" | "custom">("left");
  const [t, setT] = useState({ protein_g: "40", carb_g: "50", fat_g: "15" });
  const [adding, setAdding] = useState(false);
  const [limits, setLimits] = useState<PantryItem | null>(null);

  const solve = useAction((v: SolveIn) => api.post<Solution>("/solver", v), []);
  const add = useAction((food: Food) => api.put<PantryItem>("/pantry", { food_id: food.id }), ["pantry"]);
  const remove = useAction((id: number) => api.delete(`/pantry/${id}`), ["pantry"]);

  const toggle = (id: number) => {
    solve.reset();
    if (chosen.includes(id)) {
      setChosen(chosen.filter((x) => x !== id));
      setRequired(required.filter((x) => x !== id));
    } else if (chosen.length < MAX) setChosen([...chosen, id]);
    else toast(`Pick up to ${MAX} foods.`);
  };
  const left = day.data?.remaining;

  return (
    <main className="px-4 md:px-6 xl:px-8">
      <PageHeader title="Solver" />
      <p className="-mt-2 mb-4 max-w-prose text-[0.9375rem] text-muted-foreground md:mb-5 md:text-base">
        Pick what you have. The solver finds portions that hit your macros.
      </p>
      <div className="grid grid-cols-1 items-start gap-4 md:gap-5 lg:grid-cols-2 lg:grid-rows-[auto_1fr]">
        <Card className="grid gap-4 lg:col-start-2">
          <Segmented
            label="Macros to hit"
            value={mode}
            onChange={(m) => {
              setMode(m);
              solve.reset();
            }}
            options={[
              { value: "left", label: "What's left today" },
              { value: "custom", label: "Custom" },
            ]}
          />
          {mode === "left" ? (
            left && (
              <MacroLine
                m={{
                  kcal: Math.max(left.kcal, 0),
                  protein_g: Math.max(left.protein_g, 0),
                  carb_g: Math.max(carbsOf(left, net), 0),
                  fat_g: Math.max(left.fat_g, 0),
                  fiber_g: 0,
                }}
              />
            )
          ) : (
            <div className="grid grid-cols-3 gap-3">
              {(
                [
                  ["protein_g", "Protein"],
                  ["carb_g", carbLabel(net)],
                  ["fat_g", "Fat"],
                ] as const
              ).map(([key, label]) => (
                <Field key={key} label={label}>
                  {(id) => (
                    <NumberInput id={id} unit="g" value={t[key]} onValue={(v) => setT({ ...t, [key]: v })} />
                  )}
                </Field>
              ))}
            </div>
          )}
        </Card>

        <Card className="min-w-0 p-0 md:p-0 lg:col-start-1 lg:row-span-2 lg:row-start-1">
          <div className="flex min-h-13 items-center justify-between pl-4">
            <h2 className="font-medium md:text-lg">Your pantry</h2>
            <Button variant="ghost" onClick={() => setAdding(true)}>
              <Plus /> Add food
            </Button>
          </div>
          {pantry.isLoading && <Skeleton className="m-4 h-32 bg-raised" />}
          {pantry.data?.length === 0 && (
            <p className="px-4 pb-4 text-sm text-muted-foreground">
              Add a few foods you usually have at home, like chicken, rice and yogurt.
            </p>
          )}
          <ul className="divide-y border-t empty:hidden">
            {pantry.data?.map((p) => {
              const on = chosen.includes(p.food.id);
              const must = required.includes(p.food.id);
              const name = foodName(p.food.description, p.food.brand);
              return (
                <li key={p.food.id} className="flex items-center pr-1">
                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={on}
                    onClick={() => toggle(p.food.id)}
                    className="flex min-h-13 min-w-0 flex-1 items-center gap-3 py-2 pl-4 text-left md:min-h-16"
                  >
                    <span
                      aria-hidden
                      className={cn(
                        "grid size-5 shrink-0 place-items-center rounded-md border",
                        on ? "border-primary-strong bg-primary-strong text-white" : "border-input",
                      )}
                    >
                      {on && <Check className="size-3.5" />}
                    </span>
                    <span className="truncate text-[0.9375rem] md:text-base">{name}</span>
                  </button>
                  {on && (
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-pressed={must}
                      aria-label={`Must include ${name}`}
                      title="Must include"
                      className={cn(must && "text-primary")}
                      onClick={() => {
                        solve.reset();
                        setRequired(
                          must ? required.filter((x) => x !== p.food.id) : [...required, p.food.id],
                        );
                      }}
                    >
                      {must ? <Lock /> : <LockOpen />}
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    className="px-2 text-sm font-normal"
                    aria-label={`Portion limits for ${name}`}
                    onClick={() => setLimits(p)}
                  >
                    {n0(p.min_g)}–{n0(p.max_g)} g
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${name} from pantry`}
                    onClick={() => {
                      if (on) toggle(p.food.id);
                      remove.mutate(p.food.id);
                    }}
                  >
                    <X />
                  </Button>
                </li>
              );
            })}
          </ul>
        </Card>
        <div className="grid gap-4 lg:col-start-2">
          <Button
            size="lg"
            disabled={chosen.length === 0 || solve.isPending}
            onClick={() =>
              solve.mutate({
                food_ids: chosen,
                required_ids: required,
                target:
                  mode === "custom"
                    ? { protein_g: Number(t.protein_g), carb_g: Number(t.carb_g), fat_g: Number(t.fat_g) }
                    : null,
              })
            }
          >
            {chosen.length === 0
              ? "Pick at least one food"
              : `Solve with ${chosen.length} ${chosen.length === 1 ? "food" : "foods"}`}
          </Button>
          {!solve.data && (
            <div className="hidden min-h-64 content-center gap-3 rounded-2xl border border-dashed border-input p-8 text-muted-foreground lg:grid">
              <p className="text-lg text-foreground">Your portions show up here</p>
              <p>Pick a protein, a carb and a fat source to get closest to your macros.</p>
              <p>Tap the lock on a picked food to make sure it&apos;s used.</p>
              <p>Tap a range, like 50–350 g, to set the smallest and largest portion you&apos;d eat.</p>
            </div>
          )}
          {solve.data && (
            <Result key={solve.submittedAt} solution={solve.data} today={today} onLogged={solve.reset} />
          )}
        </div>
      </div>

      <Sheet full open={adding} onOpenChange={setAdding} title="Add to pantry">
        <div className="-mx-1 min-h-0 flex-1 overflow-y-auto overscroll-contain px-1">
          <FoodSearch
            sticky
            autoFocus
            onPick={(food) =>
              add.mutate(food, {
                onSuccess: () => {
                  if (chosen.length < MAX && !chosen.includes(food.id)) setChosen([...chosen, food.id]);
                  setAdding(false);
                },
              })
            }
          />
        </div>
      </Sheet>
      <Sheet
        open={limits !== null}
        onOpenChange={(o) => !o && setLimits(null)}
        title="Portion limits"
        description="The solver either skips a food or stays inside this range."
      >
        {limits && <Limits item={limits} onDone={() => setLimits(null)} />}
      </Sheet>
    </main>
  );
}

function Limits({ item, onDone }: { item: PantryItem; onDone: () => void }) {
  const [low, setLow] = useState(String(Math.round(item.min_g)));
  const [high, setHigh] = useState(String(Math.round(item.max_g)));
  const save = useAction(
    () => api.put("/pantry", { food_id: item.food.id, min_g: Number(low), max_g: Number(high) }),
    ["pantry"],
  );
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(undefined, { onSuccess: onDone });
      }}
    >
      <p className="text-[0.9375rem]">{foodName(item.food.description, item.food.brand)}</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="At least">
          {(id) => <NumberInput id={id} unit="g" value={low} onValue={setLow} />}
        </Field>
        <Field label="At most">
          {(id) => <NumberInput id={id} unit="g" value={high} onValue={setHigh} />}
        </Field>
      </div>
      <Button
        type="submit"
        size="lg"
        disabled={!(Number(high) >= 1) || Number(low) > Number(high) || save.isPending}
      >
        Save limits
      </Button>
    </form>
  );
}

function Result({
  solution: s,
  today,
  onLogged,
}: {
  solution: Solution;
  today: string;
  onLogged: () => void;
}) {
  const log = useLogFoods();
  const net = useNetCarbs();
  if (s.status === "nothing_to_solve") {
    return (
      <Card role="status">
        <h2 className="font-medium md:text-lg">Nothing left to fill</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Today&apos;s macros are covered. Use Custom to plan another meal.
        </p>
      </Card>
    );
  }
  return (
    <Card role="status" className="grid gap-4">
      <div>
        <h2 className="font-medium md:text-lg">
          {s.status === "exact" ? "This hits your macros" : "The closest these foods get"}
        </h2>
        {s.notes.map((n) => (
          <p key={n} className="mt-1 text-sm text-muted-foreground">
            {n}
          </p>
        ))}
      </div>
      {s.portions.length > 0 && (
        <>
          <ul className="divide-y rounded-xl border">
            {s.portions.map((p) => (
              <li key={p.food.id} className="flex items-center gap-4 p-3">
                <span className="w-20 shrink-0 text-2xl font-semibold tracking-tight">
                  {n0(p.grams)}
                  <span className="ml-1 text-sm font-normal text-muted-foreground">g</span>
                </span>
                <span className="min-w-0">
                  <span className="line-clamp-2 text-[0.9375rem] leading-snug">
                    {foodName(p.food.description, p.food.brand)}
                  </span>
                  <span className="text-xs text-muted-foreground">{n0(p.macros.kcal)} kcal</span>
                </span>
              </li>
            ))}
          </ul>
          <table className="w-full text-right text-sm">
            <thead className="text-muted-foreground">
              <tr>
                <th scope="col" className="sr-only">
                  Macro
                </th>
                <th scope="col" className="font-normal">
                  Solved
                </th>
                <th scope="col" className="font-normal">
                  Target
                </th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ["Protein", s.total.protein_g, s.target.protein_g, "bg-protein", "g"],
                  [carbLabel(net), s.total.carb_g, s.target.carb_g, "bg-carbs", "g"],
                  ["Fat", s.total.fat_g, s.target.fat_g, "bg-fat", "g"],
                  ["Calories", s.total.kcal, s.target.kcal, "bg-foreground", "kcal"],
                ] as const
              ).map(([label, got, want, color, unit]) => (
                <tr key={label}>
                  <th scope="row" className="py-1 text-left font-normal">
                    <span aria-hidden className={cn("mr-2 inline-block size-2 rounded-full", color)} />
                    {label}
                  </th>
                  <td className="font-medium">
                    {n0(got)} {unit}
                  </td>
                  <td className="text-muted-foreground">
                    {n0(want)} {unit}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Button
            size="lg"
            onClick={() => {
              log(
                s.portions.map(({ food, grams }) => ({ food, grams, meal: mealNow() })),
                today,
                "solver",
              );
              toast.success(`Logged ${n0(s.total.kcal)} kcal`);
              onLogged();
            }}
          >
            Log this meal
          </Button>
        </>
      )}
    </Card>
  );
}
