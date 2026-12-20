"use client";

import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import type { Food, Macros, Meal } from "@/lib/api";
import { carbLabel, carbsOf, foodName, MEAL_LABEL, MEALS, n0, previewMacros, servingOf } from "@/lib/format";
import { useNetCarbs } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { Button } from "../ui/button";
import { Field, NumberInput, Select } from "../ui/field";

export function MacroLine({ m }: { m: Macros }) {
  const net = useNetCarbs();
  return (
    <dl className="grid grid-cols-4 gap-2 rounded-2xl border bg-background/60 p-3 text-center">
      {[
        ["Calories", n0(m.kcal), "bg-primary"],
        ["Protein", `${n0(m.protein_g)} g`, "bg-protein"],
        [carbLabel(net), `${n0(carbsOf(m, net))} g`, "bg-carbs"],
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

const GRAM_CHIPS = [50, 100, 150, 200];
const COUNT_CHIPS = [0.5, 1, 1.5, 2];

export function PortionForm({
  food,
  onBack,
  onSubmit,
}: {
  food: Food;
  onBack: () => void;
  onSubmit: (grams: number) => void;
}) {
  // Start from the label's serving when the food has one, otherwise 100 g.
  const natural = servingOf(food).index;
  const [unit, setUnit] = useState(natural);
  const [amount, setAmount] = useState(natural >= 0 ? "1" : "100");
  const grams = Number(amount || 0) * (unit >= 0 ? food.portions[unit].grams : 1);
  const valid = grams > 0 && grams <= 5000;
  const chips = unit >= 0 ? COUNT_CHIPS : GRAM_CHIPS;

  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSubmit(Math.round(grams * 10) / 10);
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
        <div className="min-w-0 pt-2">
          <h3 className="leading-snug font-semibold">{foodName(food.description, food.brand)}</h3>
          {foodName(food.description) !== food.description && (
            <p className="mt-0.5 text-xs text-muted-foreground">{food.description}</p>
          )}
        </div>
      </div>
      <MacroLine m={previewMacros(food, grams)} />
      <div className="grid grid-cols-[1fr_1.6fr] gap-3">
        <Field label="Amount">
          {(id) => (
            <NumberInput
              id={id}
              value={amount}
              onValue={setAmount}
              onFocus={(e) => e.target.select()}
              className="text-lg font-semibold"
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
      <div role="group" aria-label="Quick picks" className="grid grid-cols-4 gap-2">
        {chips.map((c) => (
          <button
            key={c}
            type="button"
            aria-pressed={Number(amount) === c}
            onClick={() => setAmount(String(c))}
            className={cn(
              "h-11 rounded-xl border text-sm transition-colors",
              Number(amount) === c
                ? "border-primary/60 bg-primary/12 text-foreground"
                : "text-muted-foreground hover:bg-raised",
            )}
          >
            {unit >= 0 ? (c === 0.5 ? "½" : c === 1.5 ? "1½" : c) : `${c} g`}
          </button>
        ))}
      </div>
      {grams > 5000 && <p className="text-sm text-over">That&apos;s over 5 kg. Check the unit.</p>}
      <Button type="submit" size="lg" disabled={!valid}>
        Log {n0(grams)} g
      </Button>
    </form>
  );
}
