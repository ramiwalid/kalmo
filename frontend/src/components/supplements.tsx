"use client";

import { Check, Pill, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { api, type Supplement, type SupplementIn } from "@/lib/api";
import { useAction, useOnline, useSupplements, useTakeSupplement } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { Button } from "./ui/button";
import { Input } from "./ui/field";

/** Add one by name, with the dose after a comma if you like: "Creatine, 5 g". */
function AddSupplement({ autoFocus, onAdded }: { autoFocus?: boolean; onAdded?: () => void }) {
  const [text, setText] = useState("");
  const online = useOnline();
  const add = useAction((v: SupplementIn) => api.post<Supplement>("/supplements", v), ["supplements"]);
  const [name, ...rest] = text.split(",");
  const dose = rest.join(",").trim();
  return (
    <form
      className="flex gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!name.trim()) return;
        add.mutate(
          { name: name.trim(), dose: dose || null },
          {
            onSuccess: () => {
              setText("");
              onAdded?.();
            },
          },
        );
      }}
    >
      <Input
        aria-label="Supplement name and dose"
        placeholder={online ? "Add one, e.g. Creatine, 5 g" : "Reconnect to add supplements"}
        value={text}
        maxLength={160}
        autoFocus={autoFocus}
        disabled={!online}
        onChange={(e) => setText(e.target.value)}
      />
      <Button
        type="submit"
        variant="soft"
        size="icon"
        aria-label="Add supplement"
        disabled={!name.trim() || add.isPending || !online}
        className="shrink-0"
      >
        <Plus className="!size-5" />
      </Button>
    </form>
  );
}

/** Today's checklist: one tap per supplement, and it works offline. */
export function SupplementsCard({ date }: { date: string }) {
  const list = useSupplements(date);
  const take = useTakeSupplement();
  const [adding, setAdding] = useState(false);
  const items = list.data ?? [];
  const taken = items.filter((s) => s.taken).length;
  if (list.isLoading) return null;

  return (
    <section aria-label="Supplements" className="overflow-hidden rounded-2xl border bg-card">
      <div className="flex min-h-16 items-center gap-3 py-2 pr-2 pl-4 md:pl-5">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-teal-400/15 text-teal-300">
          <Pill className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="leading-tight font-semibold">Supplements</h2>
          <p className="text-sm text-muted-foreground">
            {items.length === 0 ? (
              "Check off what you take each day"
            ) : taken === items.length ? (
              <span className="text-protein">All taken</span>
            ) : (
              <>
                <span className="font-medium text-foreground tabular-nums">{taken}</span> of{" "}
                <span className="tabular-nums">{items.length}</span> taken
              </>
            )}
          </p>
        </div>
        <Button
          variant="soft"
          size="icon"
          aria-label={adding ? "Done adding" : "Add a supplement"}
          aria-expanded={adding}
          className="rounded-full"
          onClick={() => setAdding(!adding)}
        >
          {adding ? <Check className="!size-5" /> : <Plus className="!size-5" />}
        </Button>
      </div>
      {items.length > 0 && (
        <ul className="grid gap-1 px-2 pb-2 sm:grid-cols-2">
          {items.map((s) => (
            <li key={s.id}>
              <button
                type="button"
                role="checkbox"
                aria-checked={s.taken}
                onClick={() => take.mutate({ id: s.id, date, taken: !s.taken })}
                className="flex min-h-12 w-full items-center gap-3 rounded-xl px-2 text-left transition-colors hover:bg-raised active:bg-raised"
              >
                <span
                  aria-hidden
                  className={cn(
                    "grid size-6 shrink-0 place-items-center rounded-lg border-2 transition-colors",
                    s.taken ? "border-protein bg-protein text-background" : "border-input",
                  )}
                >
                  {s.taken && <Check className="size-4" strokeWidth={3} />}
                </span>
                <span className="min-w-0 flex-1">
                  <span
                    className={cn(
                      "block truncate text-[0.9375rem]",
                      s.taken && "text-muted-foreground line-through decoration-muted-foreground/60",
                    )}
                  >
                    {s.name}
                  </span>
                  {s.dose && <span className="block truncate text-xs text-muted-foreground">{s.dose}</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {(adding || items.length === 0) && (
        <div className={cn("px-4 pb-4 md:px-5", items.length > 0 && "border-t pt-3")}>
          <AddSupplement autoFocus={adding} />
        </div>
      )}
    </section>
  );
}

/** Settings: rename, change the dose, or remove. History goes with a removed supplement. */
export function SupplementManager({ today }: { today: string }) {
  const list = useSupplements(today);
  const items = list.data ?? [];
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Everything here shows on Today as a checklist. Tap one there when you&apos;ve taken it.
      </p>
      {items.length > 0 && (
        <ul className="divide-y rounded-2xl border">
          {items.map((s) => (
            <SupplementRow key={s.id} supplement={s} />
          ))}
        </ul>
      )}
      <AddSupplement />
    </div>
  );
}

function SupplementRow({ supplement: s }: { supplement: Supplement }) {
  const [name, setName] = useState(s.name);
  const [dose, setDose] = useState(s.dose ?? "");
  const save = useAction(
    (v: SupplementIn) => api.put<Supplement>(`/supplements/${s.id}`, v),
    ["supplements"],
  );
  const remove = useAction(() => api.delete(`/supplements/${s.id}`), ["supplements"]);
  const changed = name.trim() !== s.name || (dose.trim() || null) !== s.dose;
  return (
    <li>
      <form
        className="flex flex-wrap items-center gap-2 p-2 sm:flex-nowrap"
        onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim()) return;
          save.mutate(
            { name: name.trim(), dose: dose.trim() || null },
            { onSuccess: () => toast.success("Saved") },
          );
        }}
      >
        <Input
          aria-label="Name"
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
          className="min-w-0 flex-[2_1_10rem]"
        />
        <Input
          aria-label={`Dose of ${s.name}`}
          placeholder="Dose"
          value={dose}
          maxLength={80}
          onChange={(e) => setDose(e.target.value)}
          className="min-w-0 flex-[1_1_6rem]"
        />
        <div className="flex shrink-0 gap-1">
          {changed && (
            <Button type="submit" variant="soft" disabled={!name.trim() || save.isPending}>
              Save
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon"
            aria-label={`Remove ${s.name}`}
            disabled={remove.isPending}
            onClick={() => remove.mutate(undefined)}
          >
            <Trash2 />
          </Button>
        </div>
      </form>
    </li>
  );
}
