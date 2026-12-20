"use client";

import { useMutation } from "@tanstack/react-query";
import { ArrowUp, Check, Mic, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api, type AssistantIn, type AssistantReply, type DraftItem, type Meal } from "@/lib/api";
import { useDictation } from "@/lib/dictation";
import {
  addDays,
  foodName,
  MEAL_LABEL,
  MEALS,
  mealNow,
  n0,
  n1,
  previewMacros,
  sumMacros,
} from "@/lib/format";
import { useDay, useLogFoods, useOnline, useRepeatEntries } from "@/lib/hooks";
import { cn, newId } from "@/lib/utils";
import { Button } from "../ui/button";
import { asHistory, useChat, type Turn } from "./chat";
import { FoodSearch } from "./food-search";
import type { Logged } from "./log-panel";

type OnLogged = (l: Logged) => void;

const EXAMPLES = [
  "3 eggs and 2 slices of toast",
  "200g chicken, a cup of rice",
  "Protein shake and a banana",
];

export function Assistant({ date, meal, onLogged }: { date: string; meal?: Meal; onLogged?: OnLogged }) {
  const { turns, setTurns } = useChat();
  const [text, setText] = useState("");
  const online = useOnline();
  const end = useRef<HTMLDivElement>(null);

  const ask = useMutation<AssistantReply, Error, AssistantIn>({
    mutationFn: (v) => api.post("/assistant", v),
    onSuccess: ({ reply, draft }) =>
      setTurns((all) => [...all, { id: newId(), role: "assistant", text: reply, draft }]),
  });
  const send = (value: string) => {
    const said = value.trim();
    if (!said || ask.isPending) return;
    if (!online) {
      toast("Describing a meal needs a connection. Search still finds your recent foods.");
      return;
    }
    const history = asHistory(turns);
    setTurns((all) => [...all, { id: newId(), role: "user", text: said }]);
    setText("");
    ask.mutate({ text: said, history }, { onError: () => setText(said) });
  };
  const voice = useDictation((said, final) => {
    setText(said);
    if (final) send(said);
  });

  useEffect(() => {
    if (turns.length) end.current?.scrollIntoView({ block: "nearest" });
  }, [turns.length, ask.isPending]);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <div aria-live="polite" className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
        {turns.length === 0 && (
          <div className="grid gap-3">
            <p className="text-sm text-muted-foreground md:text-base">
              Say what you ate in your own words. You check the numbers before anything is logged.
            </p>
            <div className="flex flex-wrap gap-2">
              {EXAMPLES.map((e) => (
                <button
                  key={e}
                  type="button"
                  onClick={() => setText(e)}
                  className="min-h-11 rounded-full border bg-background/40 px-4 text-left text-sm text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
                >
                  {e}
                </button>
              ))}
            </div>
            <RepeatDay date={date} onLogged={onLogged} />
          </div>
        )}
        {turns.map((t) =>
          t.role === "user" ? (
            <p
              key={t.id}
              className="max-w-[85%] self-end rounded-2xl rounded-br-md bg-gradient-to-br from-primary-strong to-violet-600 px-3.5 py-2 text-[0.9375rem] text-white"
            >
              {t.text}
            </p>
          ) : (
            <div key={t.id} className="grid gap-2">
              <p className="text-[0.9375rem] whitespace-pre-line">{t.text}</p>
              {t.draft && t.draft.length > 0 && (
                <Draft turn={t} date={date} meal={meal} onLogged={onLogged} />
              )}
            </div>
          ),
        )}
        {ask.isPending && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <span aria-hidden className="size-2 animate-pulse rounded-full bg-primary" />
            Looking up your food…
          </p>
        )}
        <div ref={end} />
      </div>

      {voice.error && (
        <p role="alert" className="text-sm text-over">
          {voice.error}
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(text);
        }}
        className="flex shrink-0 items-end gap-1 rounded-2xl border border-input bg-background p-1 focus-within:border-ring"
      >
        <textarea
          aria-label="What did you eat?"
          placeholder={voice.listening ? "Listening…" : "What did you eat?"}
          rows={1}
          maxLength={2000}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send(text);
            }
          }}
          className="field-sizing-content max-h-36 min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2.5 placeholder:text-zinc-500 focus-visible:outline-none"
        />
        {voice.supported && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={voice.listening ? "Stop dictation" : "Dictate"}
            aria-pressed={voice.listening}
            onClick={voice.listening ? voice.stop : voice.start}
            className={cn("rounded-xl", voice.listening && "bg-primary-strong text-white")}
          >
            {voice.listening ? <Square /> : <Mic />}
          </Button>
        )}
        <Button
          type="submit"
          size="icon"
          aria-label="Send"
          disabled={!text.trim() || ask.isPending}
          className="rounded-xl"
        >
          <ArrowUp />
        </Button>
      </form>
    </div>
  );
}

/** Most people eat the same few things, so the day before is one tap away. */
function RepeatDay({ date, onLogged }: { date: string; onLogged?: OnLogged }) {
  const before = useDay(addDays(date, -1)).data;
  const repeat = useRepeatEntries();
  const meals = MEALS.map((meal) => ({
    meal,
    entries: before?.entries.filter((e) => e.meal === meal && e.food_id && e.grams) ?? [],
  })).filter((m) => m.entries.length > 0);
  if (meals.length === 0) return null;
  return (
    <section className="mt-3 grid gap-2">
      <h3 className="font-medium">Same as the day before</h3>
      <ul className="divide-y rounded-2xl border">
        {meals.map(({ meal, entries }) => {
          const kcal = n0(sumMacros(entries).kcal);
          return (
            <li key={meal} className="flex items-center gap-3 p-3 md:p-4">
              <div className="min-w-0 flex-1">
                <p className="text-[0.9375rem]">
                  {MEAL_LABEL[meal]} <span className="text-muted-foreground">{kcal} kcal</span>
                </p>
                <p className="line-clamp-2 text-sm text-muted-foreground">
                  {entries.map((e) => foodName(e.description).split(",")[0]).join(", ")}
                </p>
              </div>
              <Button
                variant="soft"
                aria-label={`Log ${MEAL_LABEL[meal].toLowerCase()} again`}
                onClick={() => {
                  repeat(entries, date);
                  if (!onLogged) toast.success(`Logged ${kcal} kcal`);
                  onLogged?.({ kind: "food", count: entries.length, kcal: sumMacros(entries).kcal });
                }}
              >
                Log
              </Button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Draft({
  turn,
  date,
  meal: fallback,
  onLogged,
}: {
  turn: Turn;
  date: string;
  meal?: Meal;
  onLogged?: OnLogged;
}) {
  const { setTurns } = useChat();
  const log = useLogFoods();
  const items = turn.draft ?? [];
  const [meal, setMeal] = useState<Meal>(items.find((d) => d.meal)?.meal ?? fallback ?? mealNow());
  const setItems = (draft: DraftItem[]) =>
    setTurns((all) => all.map((t) => (t.id === turn.id ? { ...t, draft } : t)));
  const change = (i: number, patch: Partial<DraftItem>) =>
    setItems(items.map((d, j) => (j === i ? { ...d, ...patch } : d)));

  const ready = items.filter((d) => d.food && d.grams > 0);
  const total = sumMacros(ready.map((d) => d.macros));

  if (turn.logged) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <Check className="size-4 text-protein" /> Logged {ready.length}{" "}
        {ready.length === 1 ? "item" : "items"}, {n0(total.kcal)} kcal
      </p>
    );
  }
  return (
    <div className="rounded-2xl border bg-background/40">
      <ul className="divide-y">
        {items.map((d, i) => (
          <DraftRow
            key={i}
            item={d}
            onChange={(patch) => change(i, patch)}
            onRemove={() => setItems(items.filter((_, j) => j !== i))}
          />
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2 border-t p-3">
        <select
          aria-label="Meal"
          value={meal}
          onChange={(e) => setMeal(e.target.value as Meal)}
          className="h-11 rounded-xl border border-input bg-background px-2"
        >
          {MEALS.map((m) => (
            <option key={m} value={m}>
              {MEAL_LABEL[m]}
            </option>
          ))}
        </select>
        <Button
          className="flex-1"
          disabled={ready.length === 0}
          onClick={() => {
            log(
              ready.map((d) => ({ food: d.food!, grams: d.grams, meal: d.meal ?? meal })),
              date,
              "assistant",
            );
            setTurns((all) => all.map((t) => (t.id === turn.id ? { ...t, logged: true } : t)));
            onLogged?.({ kind: "food", count: ready.length, kcal: total.kcal });
          }}
        >
          Log {n0(total.kcal)} kcal
        </Button>
      </div>
    </div>
  );
}

function DraftRow({
  item,
  onChange,
  onRemove,
}: {
  item: DraftItem;
  onChange: (patch: Partial<DraftItem>) => void;
  onRemove: () => void;
}) {
  const { food, clarification, alternatives } = item;
  const [swapping, setSwapping] = useState(false);
  const [grams, setGrams] = useState(n1(item.grams).replaceAll(",", ""));
  const pick = (next: NonNullable<DraftItem["food"]>, g: number, patch: Partial<DraftItem> = {}) => {
    setGrams(String(Math.round(g * 10) / 10));
    setSwapping(false);
    onChange({ food: next, grams: g, macros: previewMacros(next, g), confident: true, ...patch });
  };

  return (
    <li className="grid gap-2 p-3">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-[0.9375rem] leading-snug">
            {food ? foodName(food.description, food.brand) : item.text}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {food
              ? [!item.confident && `Closest match for “${item.text}”`, item.assumption]
                  .filter(Boolean)
                  .join(" · ")
              : "No match found. Search for it below, or remove it."}
          </p>
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Remove ${item.text}`}
          onClick={onRemove}
          className="-mt-2 -mr-2"
        >
          <X />
        </Button>
      </div>

      {food && (
        <div className="flex items-center gap-3">
          <label className="relative w-28">
            <span className="sr-only">Grams of {item.text}</span>
            <input
              inputMode="decimal"
              value={grams}
              onChange={(e) => {
                const v = e.target.value.replace(",", ".");
                if (!/^\d*\.?\d*$/.test(v)) return;
                setGrams(v);
                const g = Math.min(Number(v) || 0, 5000);
                onChange({ grams: g, macros: previewMacros(food, g), assumption: null, clarification: null });
              }}
              className="h-11 w-full rounded-xl border border-input bg-background pr-7 pl-3"
            />
            <span className="pointer-events-none absolute inset-y-0 right-3 grid place-items-center text-sm text-muted-foreground">
              g
            </span>
          </label>
          <p className="flex-1 text-sm text-muted-foreground">
            <span className="text-foreground">{n0(item.macros.kcal)} kcal</span> · {n0(item.macros.protein_g)}{" "}
            g protein
          </p>
          <Button
            variant="ghost"
            className="-mr-2 px-2 text-sm"
            aria-expanded={swapping}
            onClick={() => setSwapping(!swapping)}
          >
            Swap
          </Button>
        </div>
      )}

      {clarification && (
        <div role="group" aria-label={clarification.question} className="grid gap-2">
          <p className="text-sm">{clarification.question}</p>
          <div className="flex flex-wrap gap-2">
            {clarification.options.map((o) => (
              <button
                key={o.label}
                type="button"
                onClick={() =>
                  pick(o.food, o.grams, { clarification: null, assumption: o.label, macros: o.macros })
                }
                className="min-h-11 rounded-xl border border-input px-3 text-sm hover:bg-raised"
              >
                {o.label} <span className="text-muted-foreground">{n0(o.macros.kcal)} kcal</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {(swapping || !food) && (
        <div className="grid gap-2">
          {alternatives.length > 0 && (
            <ul className="grid">
              {alternatives.slice(0, 4).map((a) => (
                <li key={a.id}>
                  <button
                    type="button"
                    onClick={() => pick(a, item.grams || 100, { clarification: null })}
                    className="flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-2 text-left text-sm hover:bg-raised"
                  >
                    <span className="truncate">{foodName(a.description, a.brand)}</span>
                    {/* What picking it would log: the same amount, this food. */}
                    <span className="shrink-0 text-muted-foreground">
                      {n0((a.kcal * (item.grams || 100)) / 100)} kcal
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <FoodSearch onPick={(f) => pick(f, item.grams || 100, { clarification: null, assumption: null })} />
        </div>
      )}
    </li>
  );
}
