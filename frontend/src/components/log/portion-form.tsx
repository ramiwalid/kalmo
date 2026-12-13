"use client";

import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import type { Food, Macros, Meal } from "@/lib/api";
import { foodName, MEAL_LABEL, MEALS, n0 } from "@/lib/format";
import { Button } from "../ui/button";
import { Field, NumberInput, Select } from "../ui/field";
import { previewMacros } from "@/lib/format";

export function MacroLine({ m }: { m: Macros }) {
  return (
    <dl className="grid grid-cols-4 gap-2 rounded-lg border bg-background p-3 text-center">
      {[
        ["Calories", n0(m.kcal), "bg-foreground"],
        ["Protein", `${n0(m.protein_g)} g`, "bg-protein"],
        ["Carbs", `${n0(m.carb_g)} g`, "bg-carbs"],
        ["Fat", `${n0(m.fat_g)} g`, "bg-fat"],
      ].map(([label, value, dot]) => (
        <div key={label} className="flex flex-col-reverse">
          <dt className="flex items-center justify-center gap-1.5 text-xs text-muted-foreground">
            <span aria-hidden className={`size-1.5 rounded-full ${dot}`} />
            {label}
          </dt>
          <dd className="text-lg font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function MealSelect({ value, onChange }: { value: Meal; onChange: (m: Meal) => void }) {
  return (
    <Field label="Meal">
      {(id) => (
        <Select id={id} value={value} onChange={(e) => onChange(e.target.value as Meal)}>
          {MEALS.map((m) => (
            <option key={m} value={m}>
              {MEAL_LABEL[m]}
            </option>
          ))}
        </Select>
      )}
    </Field>
  );
}

export function PortionForm({
  food,
  meal: initialMeal,
  onBack,
  onSubmit,
}: {
  food: Food;
  meal: Meal;
  onBack: () => void;
  onSubmit: (grams: number, meal: Meal) => void;
}) {
  // Start from one natural portion when the food has one, otherwise 100 g.
  const natural = food.portions.findIndex((p) => !/^(oz|lb|g)$/.test(p.label));
  const [unit, setUnit] = useState(natural);
  const [amount, setAmount] = useState(natural >= 0 ? "1" : "100");
  const [meal, setMeal] = useState(initialMeal);
  const grams = Number(amount || 0) * (unit >= 0 ? food.portions[unit].grams : 1);
  const valid = grams > 0 && grams <= 5000;

  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSubmit(Math.round(grams * 10) / 10, meal);
      }}
    >
      <div className="flex items-start gap-1">
        <Button
          variant="ghost"
          size="icon"
          aria-label="Back to search"
          onClick={onBack}
          className="-ml-3 shrink-0"
        >
          <ArrowLeft />
        </Button>
        <div className="pt-2">
          <h3 className="leading-snug font-medium">{foodName(food.description, food.brand)}</h3>
          {foodName(food.description) !== food.description && (
            <p className="mt-0.5 text-xs text-muted-foreground">{food.description}</p>
          )}
        </div>
      </div>
      <div className="grid grid-cols-[1fr_1.6fr] gap-3">
        <Field label="Amount">
          {(id) => (
            <NumberInput
              id={id}
              value={amount}
              onValue={setAmount}
              autoFocus
              onFocus={(e) => e.target.select()}
            />
          )}
        </Field>
        <Field label="Unit">
          {(id) => (
            <Select
              id={id}
              value={unit}
              onChange={(e) => {
                const next = Number(e.target.value);
                setUnit(next);
                setAmount(next >= 0 ? "1" : String(Math.round(grams) || 100));
              }}
            >
              <option value={-1}>grams</option>
              {food.portions.map((p, i) => (
                <option key={i} value={i}>
                  {p.label} ({n0(p.grams)} g)
                </option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      <MealSelect value={meal} onChange={setMeal} />
      <MacroLine m={previewMacros(food, grams)} />
      {grams > 5000 && <p className="text-sm text-over">That&apos;s over 5 kg. Check the unit.</p>}
      <Button type="submit" size="lg" disabled={!valid}>
        Log {n0(grams)} g
      </Button>
    </form>
  );
}
