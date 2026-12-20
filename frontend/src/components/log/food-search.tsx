"use client";

import { Loader2, Search, X } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import type { Food } from "@/lib/api";
import { foodName, n0 } from "@/lib/format";
import { useFoodSearch, useOnline, useRecentFoods } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { Input } from "../ui/field";

/**
 * Type to search; with nothing typed, or offline, it shows recent foods. With `sticky`, the field
 * stays pinned to the top of whatever scrolls it, so results scroll beneath it.
 */
export function FoodSearch({
  onPick,
  autoFocus,
  sticky,
  footer,
}: {
  onPick: (food: Food) => void;
  autoFocus?: boolean;
  sticky?: boolean;
  footer?: ReactNode;
}) {
  const [text, setText] = useState("");
  const field = useRef<HTMLInputElement>(null);
  const online = useOnline();
  const query = text.trim().toLowerCase();
  const search = useFoodSearch(online ? text : "");
  const recent = useRecentFoods();

  const searching = online && query.length >= 2;
  const foods = searching
    ? (search.data ?? [])
    : (recent.data ?? []).filter((f) => `${f.brand ?? ""} ${f.description}`.toLowerCase().includes(query));
  const busy = searching && search.isFetching;

  return (
    <div className="grid min-w-0 gap-1">
      <div className={cn("relative", sticky && "sticky top-0 z-10 -mx-1 bg-card px-1 pb-2")}>
        <Search className="pointer-events-none absolute top-3.5 left-4 size-4 text-muted-foreground" />
        <Input
          ref={field}
          type="search"
          enterKeyHint="search"
          aria-label="Search foods"
          placeholder="Search foods"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          autoFocus={autoFocus}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // Enter closes the keyboard, so the whole list is in view.
            if (e.key === "Enter") e.currentTarget.blur();
          }}
          className="h-12 rounded-2xl pr-11 pl-10"
        />
        {busy ? (
          <Loader2 className="pointer-events-none absolute top-4 right-4 size-4 animate-spin text-muted-foreground" />
        ) : (
          text && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => {
                setText("");
                field.current?.focus();
              }}
              className="absolute top-0.5 right-1.5 grid size-11 place-items-center rounded-full text-muted-foreground hover:text-foreground"
            >
              <X className="size-4" />
            </button>
          )
        )}
      </div>
      {!searching && foods.length > 0 && (
        <h3 className="px-1 pt-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">
          Recent
        </h3>
      )}
      <ul className="grid min-w-0">
        {foods.map((f) => (
          <li key={f.id} className="min-w-0">
            <button
              type="button"
              onClick={() => onPick(f)}
              className="flex min-h-14 w-full min-w-0 items-center justify-between gap-3 rounded-xl px-2 py-2 text-left transition-colors hover:bg-raised active:bg-raised"
            >
              <span className="min-w-0 flex-1">
                <span className="line-clamp-2 text-[0.9375rem] leading-snug break-words">
                  {foodName(f.description, f.brand)}
                </span>
                <span className="mt-0.5 flex gap-2 text-xs text-muted-foreground">
                  <span>
                    <span className="text-protein">P</span> {n0(f.protein_g)}
                  </span>
                  <span>
                    <span className="text-carbs">C</span> {n0(f.carb_g)}
                  </span>
                  <span>
                    <span className="text-fat">F</span> {n0(f.fat_g)}
                  </span>
                  <span>per 100 g</span>
                </span>
              </span>
              <span className="shrink-0 text-right">
                <span className="block text-[0.9375rem] font-semibold">{n0(f.kcal)}</span>
                <span className="block text-xs text-muted-foreground">kcal</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {searching && search.isError && (
        <p className="px-1 text-sm text-muted-foreground">
          Search isn&apos;t responding. Try again in a moment.
        </p>
      )}
      {searching && search.isSuccess && foods.length === 0 && (
        <p className="px-1 text-sm text-muted-foreground">
          Nothing matches “{text.trim()}”. Try fewer words.
        </p>
      )}
      {!searching && foods.length === 0 && recent.isSuccess && (
        <p className="px-1 text-sm text-muted-foreground">
          {online
            ? query
              ? "Keep typing to search."
              : "Foods you log will show up here."
            : "Offline, so only your recent foods can be searched."}
        </p>
      )}
      {footer}
    </div>
  );
}
