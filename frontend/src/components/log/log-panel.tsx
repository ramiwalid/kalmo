"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type CustomFoodIn, type Food, type Meal } from "@/lib/api";
import { mealNow, n0 } from "@/lib/format";
import { useAction, useLogFoods, useMeals, useQuickAdd } from "@/lib/hooks";
import { Button } from "../ui/button";
import { Field, Input, NumberInput } from "../ui/field";
import { Segmented } from "../ui/segmented";
import { Assistant } from "./assistant";
import { FoodSearch } from "./food-search";
import { MealSelect, PortionForm } from "./portion-form";

type Tab = "describe" | "search" | "saved" | "quick";
const TABS: { value: Tab; label: string }[] = [
  { value: "describe", label: "Describe" },
  { value: "search", label: "Search" },
  { value: "saved", label: "Meals" },
  { value: "quick", label: "Quick" },
];

export function LogPanel({
  date,
  meal = mealNow(),
  onLogged,
}: {
  date: string;
  meal?: Meal;
  onLogged?: () => void;
}) {
  const [tab, setTab] = useState<Tab>("describe");
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <Segmented label="How to log" options={TABS} value={tab} onChange={setTab} />
      {tab === "describe" && <Assistant date={date} onLogged={onLogged} />}
      {tab === "search" && <SearchTab date={date} meal={meal} onLogged={onLogged} />}
      {tab === "saved" && <SavedTab date={date} meal={meal} onLogged={onLogged} />}
      {tab === "quick" && <QuickTab date={date} meal={meal} onLogged={onLogged} />}
    </div>
  );
}

type TabProps = { date: string; meal: Meal; onLogged?: () => void };

export function SearchTab({ date, meal, onLogged }: TabProps) {
  const log = useLogFoods();
  const [food, setFood] = useState<Food | null>(null);
  const [creating, setCreating] = useState(false);

  if (creating)
    return (
      <CustomFood
        onDone={(f) => {
          setCreating(false);
          if (f) setFood(f);
        }}
      />
    );
  if (food) {
    return (
      <PortionForm
        key={food.id}
        food={food}
        meal={meal}
        onBack={() => setFood(null)}
        onSubmit={(grams, chosen) => {
          log([{ food, grams, meal: chosen }], date, "search");
          toast.success(`Logged ${n0((food.kcal * grams) / 100)} kcal`);
          setFood(null);
          onLogged?.();
        }}
      />
    );
  }
  return (
    <FoodSearch
      onPick={setFood}
      footer={
        <Button variant="secondary" onClick={() => setCreating(true)}>
          Add a food from its label
        </Button>
      }
    />
  );
}

function CustomFood({ onDone }: { onDone: (food: Food | null) => void }) {
  const create = useAction((v: CustomFoodIn) => api.post<Food>("/foods", v), ["recent", "search"]);
  const [name, setName] = useState("");
  const [v, setV] = useState({ serving_g: "", kcal: "", protein_g: "", carb_g: "", fat_g: "" });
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
          },
          { onSuccess: onDone },
        );
      }}
    >
      <Field label="Name">
        {(id) => (
          <Input id={id} value={name} maxLength={200} autoFocus onChange={(e) => setName(e.target.value)} />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        {field("serving_g", "Serving size", "g")}
        {field("kcal", "Calories per serving", "kcal")}
      </div>
      <div className="grid grid-cols-3 gap-3">
        {field("protein_g", "Protein", "g")}
        {field("carb_g", "Carbs", "g")}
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
      <p className="text-sm text-muted-foreground">
        {meals.isLoading
          ? "Loading your meals…"
          : "No saved meals yet. On Today, use “Save as meal” under any meal you'll eat again."}
      </p>
    );
  }
  return (
    <ul className="divide-y rounded-xl border">
      {meals.data.map((m) => (
        <li key={m.id} className="flex items-center gap-2 p-3">
          <div className="min-w-0 flex-1">
            <p className="truncate text-[0.9375rem]">{m.name}</p>
            <p className="text-sm text-muted-foreground">
              {n0(m.total.kcal)} kcal · {n0(m.total.protein_g)} g protein · {m.items.length}{" "}
              {m.items.length === 1 ? "item" : "items"}
            </p>
          </div>
          <Button
            variant="ghost"
            className="px-2 text-sm"
            aria-label={`Delete ${m.name}`}
            onClick={() => remove.mutate(m.id)}
          >
            Delete
          </Button>
          <Button
            variant="secondary"
            aria-label={`Log ${m.name}`}
            onClick={() => {
              log(
                m.items.map(({ food, grams }) => ({ food, grams, meal })),
                date,
                "meal",
              );
              toast.success(`Logged ${m.name}`);
              onLogged?.();
            }}
          >
            Log
          </Button>
        </li>
      ))}
    </ul>
  );
}

export function QuickTab({ date, meal: initial, onLogged }: TabProps) {
  const add = useQuickAdd();
  const [meal, setMeal] = useState(initial);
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
        toast.success(`Logged ${n0(kcal)} kcal`);
        setName("");
        setV({ kcal: "", protein_g: "", carb_g: "", fat_g: "" });
        onLogged?.();
      }}
    >
      <div className="grid grid-cols-2 gap-3">
        {field("kcal", "Calories", "kcal")}
        <MealSelect value={meal} onChange={setMeal} />
      </div>
      <div className="grid grid-cols-3 gap-3">
        {field("protein_g", "Protein", "g")}
        {field("carb_g", "Carbs", "g")}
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
