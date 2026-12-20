"use client";

import { Bookmark, Scale, Search, Sparkles, Trash2, Zap } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { api, type CustomFoodIn, type Food, type Meal } from "@/lib/api";
import { carbLabel, MEAL_LABEL, n0 } from "@/lib/format";
import { useAction, useLogFoods, useMeals, useNetCarbs, useQuickAdd } from "@/lib/hooks";
import { WeighInForm } from "../today/weigh-in";
import { Button } from "../ui/button";
import { Field, Input, NumberInput } from "../ui/field";
import { Segmented } from "../ui/segmented";
import { Assistant } from "./assistant";
import { FoodSearch } from "./food-search";
import { PortionForm } from "./portion-form";

export type LogMode = "search" | "describe" | "saved" | "quick" | "weight";
export type Logged = { kind: "food"; count: number; kcal: number } | { kind: "weight" };

const MODES = [
  { value: "search" as const, label: "Search", icon: Search },
  { value: "describe" as const, label: "Describe", icon: Sparkles },
  { value: "saved" as const, label: "Meals", icon: Bookmark },
  { value: "quick" as const, label: "Quick", icon: Zap },
  { value: "weight" as const, label: "Weight", icon: Scale },
];

/** Every way to log, behind one row of tabs. The parent owns the tab and the meal. */
export function LogPanel({
  date,
  mode,
  onMode,
  meal,
  onLogged,
}: {
  date: string;
  mode: LogMode;
  onMode: (m: LogMode) => void;
  meal: Meal;
  onLogged?: (l: Logged) => void;
}) {
  const props = { date, meal, onLogged };
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <Segmented label="How to log" options={MODES} value={mode} onChange={onMode} className="shrink-0" />
      {mode === "describe" ? (
        <Assistant {...props} />
      ) : (
        <div className="-mx-1 min-h-0 flex-1 overflow-y-auto overscroll-contain px-1 pb-1">
          {mode === "search" && <SearchTab {...props} />}
          {mode === "saved" && <SavedTab {...props} />}
          {mode === "quick" && <QuickTab {...props} />}
          {mode === "weight" && <WeighInForm today={date} onDone={() => onLogged?.({ kind: "weight" })} />}
        </div>
      )}
    </div>
  );
}

/** Inside the logger its running total confirms each log, and a toast would cover the sheet's header. */
function notify(onLogged: TabProps["onLogged"], message: string) {
  if (!onLogged) toast.success(message);
}

type TabProps = { date: string; meal: Meal; onLogged?: (l: Logged) => void };

export function SearchTab({ date, meal, onLogged }: TabProps) {
  const log = useLogFoods();
  const [food, setFood] = useState<Food | null>(null);
  // A barcode when adding a scanned product nobody knew; "" when adding by hand.
  const [creating, setCreating] = useState<string | null>(null);

  if (creating !== null)
    return (
      <CustomFood
        barcode={creating || undefined}
        onDone={(f) => {
          setCreating(null);
          if (f) setFood(f);
        }}
      />
    );
  if (food) {
    return (
      <PortionForm
        key={food.id}
        food={food}
        onBack={() => setFood(null)}
        onSubmit={(grams) => {
          const kcal = (food.kcal * grams) / 100;
          log([{ food, grams, meal }], date, "search");
          notify(onLogged, `Logged ${n0(kcal)} kcal to ${MEAL_LABEL[meal].toLowerCase()}`);
          setFood(null);
          onLogged?.({ kind: "food", count: 1, kcal });
        }}
      />
    );
  }
  return (
    <FoodSearch
      sticky
      onPick={setFood}
      onMissingBarcode={setCreating}
      footer={
        <Button variant="secondary" className="mt-2" onClick={() => setCreating("")}>
          Add a food from its label
        </Button>
      }
    />
  );
}

function CustomFood({ barcode, onDone }: { barcode?: string; onDone: (food: Food | null) => void }) {
  const create = useAction((v: CustomFoodIn) => api.post<Food>("/foods", v), ["recent", "search"]);
  const [name, setName] = useState("");
  const [v, setV] = useState({ serving_g: "", kcal: "", protein_g: "", carb_g: "", fat_g: "", fiber_g: "" });
  const field = (key: keyof typeof v, label: string, unit: string) => (
    <Field label={label}>
      {(id) => <NumberInput id={id} unit={unit} value={v[key]} onValue={(x) => setV({ ...v, [key]: x })} />}
    </Field>
  );
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate(
          {
            description: name.trim(),
            serving_g: Number(v.serving_g),
            kcal: Number(v.kcal),
            protein_g: Number(v.protein_g),
            carb_g: Number(v.carb_g),
            fat_g: Number(v.fat_g),
            fiber_g: v.fiber_g === "" ? null : Number(v.fiber_g),
            barcode: barcode ?? null,
          },
          { onSuccess: onDone },
        );
      }}
    >
      {barcode && (
        <p className="text-sm text-muted-foreground">
          Copy the numbers from the label. Scanning barcode <span className="tabular-nums">{barcode}</span>{" "}
          will find this food from now on.
        </p>
      )}
      <Field label="Name">
        {(id) => (
          <Input id={id} value={name} maxLength={200} autoFocus onChange={(e) => setName(e.target.value)} />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        {field("serving_g", "Serving size", "g")}
        {field("kcal", "Calories per serving", "kcal")}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {field("protein_g", "Protein", "g")}
        {field("carb_g", "Total carbs", "g")}
        {field("fiber_g", "Fiber", "g")}
        {field("fat_g", "Fat", "g")}
      </div>
      <div className="flex gap-2">
        <Button variant="secondary" onClick={() => onDone(null)}>
          Cancel
        </Button>
        <Button
          type="submit"
          className="flex-1"
          disabled={!name.trim() || !Number(v.serving_g) || v.kcal === "" || create.isPending}
        >
          Save food
        </Button>
      </div>
    </form>
  );
}

export function SavedTab({ date, meal, onLogged }: TabProps) {
  const meals = useMeals();
  const log = useLogFoods();
  const remove = useAction((id: number) => api.delete(`/meals/${id}`), ["meals"]);
  if (!meals.data?.length) {
    return (
      <div className="grid justify-items-center gap-2 rounded-2xl border border-dashed border-input px-6 py-10 text-center">
        <Bookmark className="size-6 text-primary" />
        <p className="font-medium">{meals.isLoading ? "Loading your meals…" : "No saved meals yet"}</p>
        {!meals.isLoading && (
          <p className="max-w-xs text-sm text-muted-foreground">
            On Today, tap Save next to any meal you eat often. It shows up here for one-tap logging.
          </p>
        )}
      </div>
    );
  }
  return (
    <ul className="grid gap-2">
      {meals.data.map((m) => (
        <li key={m.id} className="flex items-center gap-1 rounded-2xl border bg-background/40 p-2 pl-4">
          <div className="min-w-0 flex-1">
            <p className="truncate text-[0.9375rem] font-medium">{m.name}</p>
            <p className="text-sm text-muted-foreground">
              {n0(m.total.kcal)} kcal · {n0(m.total.protein_g)} g protein · {m.items.length}{" "}
              {m.items.length === 1 ? "item" : "items"}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label={`Delete ${m.name}`}
            onClick={() => remove.mutate(m.id)}
          >
            <Trash2 />
          </Button>
          <Button
            variant="soft"
            aria-label={`Log ${m.name}`}
            onClick={() => {
              log(
                m.items.map(({ food, grams }) => ({ food, grams, meal })),
                date,
                "meal",
              );
              notify(onLogged, `Logged ${m.name}`);
              onLogged?.({ kind: "food", count: m.items.length, kcal: m.total.kcal });
            }}
          >
            Log
          </Button>
        </li>
      ))}
    </ul>
  );
}

export function QuickTab({ date, meal, onLogged }: TabProps) {
  const add = useQuickAdd();
  const net = useNetCarbs();
  const [name, setName] = useState("");
  const [v, setV] = useState({ kcal: "", protein_g: "", carb_g: "", fat_g: "" });
  const kcal = Number(v.kcal);
  const field = (key: keyof typeof v, label: string, unit: string) => (
    <Field label={label}>
      {(id) => <NumberInput id={id} unit={unit} value={v[key]} onValue={(x) => setV({ ...v, [key]: x })} />}
    </Field>
  );
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!(kcal > 0 && kcal <= 6000)) return;
        add(date, meal, {
          description: name.trim() || "Quick add",
          kcal,
          protein_g: Number(v.protein_g),
          carb_g: Number(v.carb_g),
          fat_g: Number(v.fat_g),
        });
        notify(onLogged, `Logged ${n0(kcal)} kcal to ${MEAL_LABEL[meal].toLowerCase()}`);
        setName("");
        setV({ kcal: "", protein_g: "", carb_g: "", fat_g: "" });
        onLogged?.({ kind: "food", count: 1, kcal });
      }}
    >
      <p className="text-sm text-muted-foreground">
        For when you know the numbers, like from a menu or a label.
      </p>
      {field("kcal", "Calories", "kcal")}
      <div className="grid grid-cols-3 gap-3">
        {field("protein_g", "Protein", "g")}
        {field("carb_g", carbLabel(net), "g")}
        {field("fat_g", "Fat", "g")}
      </div>
      <Field label="Name (optional)">
        {(id) => (
          <Input
            id={id}
            value={name}
            maxLength={120}
            placeholder="Quick add"
            onChange={(e) => setName(e.target.value)}
          />
        )}
      </Field>
      <Button type="submit" size="lg" disabled={!(kcal > 0 && kcal <= 6000)}>
        Log {kcal > 0 ? `${n0(kcal)} kcal` : "calories"}
      </Button>
    </form>
  );
}
