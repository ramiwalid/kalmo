"use client";

import { Search } from "lucide-react";
import { useState, type ReactNode } from "react";
import type { Food } from "@/lib/api";
import { foodName, n0 } from "@/lib/format";
import { useFoodSearch, useOnline, useRecentFoods } from "@/lib/hooks";
import { Input } from "../ui/field";

/** Type to search; with nothing typed, or offline, it shows recent foods. */
export function FoodSearch({
  onPick,
  autoFocus,
  footer,
}: {
  onPick: (food: Food) => void;
  autoFocus?: boolean;
  footer?: ReactNode;
}) {
  const [text, setText] = useState("");
  const online = useOnline();
  const query = text.trim().toLowerCase();
  const search = useFoodSearch(online ? text : "");
  const recent = useRecentFoods();

  const searching = online && query.length >= 2;
  const foods = searching
    ? (search.data ?? [])
    : (recent.data ?? []).filter((f) => `${f.brand ?? ""} ${f.description}`.toLowerCase().includes(query));

  return (
    <div className="grid gap-2">
      <div className="relative">
        <Search className="pointer-events-none absolute top-3.5 left-3 size-4 text-muted-foreground" />
        <Input
          type="search"
          aria-label="Search foods"
          placeholder="Search foods"
          autoComplete="off"
          autoFocus={autoFocus}
          value={text}
          onChange={(e) => setText(e.target.value)}
          className="pl-9"
        />
      </div>
      {!searching && foods.length > 0 && <h3 className="mt-1 text-sm text-muted-foreground">Recent</h3>}
      <ul>
        {foods.map((f) => (
          <li key={f.id}>
            <button
              type="button"
              onClick={() => onPick(f)}
              className="flex min-h-13 w-full items-center justify-between gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-raised"
            >
              <span className="min-w-0">
                <span className="line-clamp-2 text-[0.9375rem] leading-snug">
                  {foodName(f.description, f.brand)}
                </span>
                <span className="text-xs text-muted-foreground">
                  {n0(f.protein_g)} P · {n0(f.carb_g)} C · {n0(f.fat_g)} F per 100 g
                </span>
              </span>
              <span className="shrink-0 text-right text-sm">
                {n0(f.kcal)} <span className="text-muted-foreground">kcal</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {searching && search.isError && (
        <p className="text-sm text-muted-foreground">Search isn&apos;t responding. Try again in a moment.</p>
      )}
      {searching && search.isSuccess && foods.length === 0 && (
        <p className="text-sm text-muted-foreground">Nothing matches “{text.trim()}”. Try fewer words.</p>
      )}
      {!searching && foods.length === 0 && recent.isSuccess && (
        <p className="text-sm text-muted-foreground">
          {online
            ? "Foods you log will show up here."
            : "Offline, so only your recent foods can be searched."}
        </p>
      )}
      {footer}
    </div>
  );
}
