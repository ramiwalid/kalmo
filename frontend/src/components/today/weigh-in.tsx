"use client";

import { Scale } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { n1, toKg, weightUnit } from "@/lib/format";
import { useUnits, useWeighIn } from "@/lib/hooks";
import { Button } from "../ui/button";
import { Field, Input, NumberInput } from "../ui/field";
import { Sheet } from "../ui/sheet";

export function WeighInButton({ date, className }: { date: string; className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="secondary" className={className} onClick={() => setOpen(true)}>
        <Scale /> Log weight
      </Button>
      <Sheet
        open={open}
        onOpenChange={setOpen}
        title="Log weight"
        description="Any time works. The trend line evens out daily swings."
      >
        <WeighInForm today={date} onDone={() => setOpen(false)} />
      </Sheet>
    </>
  );
}

function WeighInForm({ today, onDone }: { today: string; onDone: () => void }) {
  const units = useUnits();
  const weigh = useWeighIn();
  const [value, setValue] = useState("");
  const [date, setDate] = useState(today);
  const kg = toKg(Number(value), units);
  const valid = kg >= 30 && kg <= 350 && date && date <= today;
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        weigh.mutate({ date, weight_kg: Math.round(kg * 100) / 100 });
        toast.success(`Logged ${n1(Number(value))} ${weightUnit(units)}`);
        onDone();
      }}
    >
      <div className="grid grid-cols-2 gap-3">
        <Field label="Weight">
          {(id) => (
            <NumberInput id={id} unit={weightUnit(units)} value={value} onValue={setValue} autoFocus />
          )}
        </Field>
        <Field label="Date">
          {(id) => (
            <Input id={id} type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} />
          )}
        </Field>
      </div>
      <Button type="submit" size="lg" disabled={!valid}>
        Save weight
      </Button>
    </form>
  );
}
