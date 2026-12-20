"use client";

import { useState } from "react";
import { toast } from "sonner";
import type { LogEntry } from "@/lib/api";
import { foodName } from "@/lib/format";
import { useDeleteEntry, useEditEntry, useRestoreEntry } from "@/lib/hooks";
import { MacroLine, MealSelect } from "../log/portion-form";
import { Button } from "../ui/button";
import { Field, NumberInput } from "../ui/field";
import { Sheet } from "../ui/sheet";

export function EntrySheet({ entry, onClose }: { entry: LogEntry | null; onClose: () => void }) {
  return (
    <Sheet
      open={entry !== null}
      onOpenChange={(open) => !open && onClose()}
      title={entry ? foodName(entry.description) : ""}
    >
      {entry && <EntryForm key={entry.id} entry={entry} onClose={onClose} />}
    </Sheet>
  );
}

function EntryForm({ entry, onClose }: { entry: LogEntry; onClose: () => void }) {
  const edit = useEditEntry();
  const remove = useDeleteEntry();
  const restore = useRestoreEntry();
  const [grams, setGrams] = useState(entry.grams ? String(Math.round(entry.grams * 10) / 10) : "");
  const [meal, setMeal] = useState(entry.meal);
  const g = Number(grams);
  const valid = entry.grams === null || (g > 0 && g <= 5000);
  const k = entry.grams ? g / entry.grams : 1;
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        edit.mutate({ entry, meal, ...(entry.grams ? { grams: g } : {}) });
        onClose();
      }}
    >
      <div className="grid grid-cols-2 gap-3">
        {entry.grams !== null && (
          <Field label="Amount">
            {(id) => (
              <NumberInput
                id={id}
                unit="g"
                value={grams}
                onValue={setGrams}
                onFocus={(e) => e.target.select()}
              />
            )}
          </Field>
        )}
        <MealSelect value={meal} onChange={setMeal} />
      </div>
      <MacroLine
        m={{
          kcal: entry.kcal * k,
          protein_g: entry.protein_g * k,
          carb_g: entry.carb_g * k,
          fat_g: entry.fat_g * k,
          fiber_g: entry.fiber_g * k,
        }}
      />
      <div className="flex gap-2">
        <Button
          variant="secondary"
          size="lg"
          onClick={() => {
            remove.mutate({ entry });
            onClose();
            toast("Removed", { action: { label: "Undo", onClick: () => restore(entry) } });
          }}
        >
          Delete
        </Button>
        <Button type="submit" size="lg" className="flex-1" disabled={!valid}>
          Save
        </Button>
      </div>
    </form>
  );
}
