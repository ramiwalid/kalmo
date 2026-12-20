"use client";

import {
  keepPreviousData,
  onlineManager,
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore } from "react";
import {
  api,
  type CheckIn,
  type Day,
  type Food,
  type Insights,
  type LogEntry,
  type LogIn,
  type Me,
  type Meal,
  type PantryItem,
  type Recovery,
  type SavedMeal,
  type Supplement,
  type Trends,
} from "./api";
import { isoDate, previewMacros } from "./format";
import { QUEUED } from "./offline";
import type { AddVars, DeleteVars, EditVars, SupplementVars, WeighVars } from "./offline";
import { newId } from "./utils";

// --- queries ---------------------------------------------------------------------------------

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: () => api.get<Me>("/me"), retry: false });
export const useUnits = () => useMe().data?.profile?.units ?? "metric";
export const useNetCarbs = () => useMe().data?.profile?.net_carbs ?? false;
export const useDay = (date: string) =>
  useQuery({ queryKey: ["day", date], queryFn: () => api.get<Day>(`/days/${date}`) });
export const useTrends = (days: number) =>
  useQuery({
    queryKey: ["trends", days],
    queryFn: () => api.get<Trends>(`/trends?days=${days}`),
    placeholderData: keepPreviousData,
  });
export const useCheckIn = () =>
  useQuery({ queryKey: ["checkin"], queryFn: () => api.get<CheckIn>("/checkin") });
export const useInsights = () =>
  useQuery({ queryKey: ["insights"], queryFn: () => api.get<Insights>("/insights") });
export const useRecovery = (date: string, enabled: boolean) =>
  useQuery({
    queryKey: ["recovery", date],
    queryFn: () => api.get<Recovery>(`/recovery/${date}`),
    enabled,
  });
export const usePantry = () =>
  useQuery({ queryKey: ["pantry"], queryFn: () => api.get<PantryItem[]>("/pantry") });
export const useMeals = () =>
  useQuery({ queryKey: ["meals"], queryFn: () => api.get<SavedMeal[]>("/meals") });
export const useSupplements = (date: string) =>
  useQuery({
    queryKey: ["supplements", date],
    queryFn: () => api.get<Supplement[]>(`/supplements?date=${date}`),
    enabled: Boolean(date),
  });
export const useRecentFoods = () =>
  useQuery({ queryKey: ["recent"], queryFn: () => api.get<Food[]>("/foods/recent") });

export function useFoodSearch(text: string) {
  const q = useDebounced(text.trim(), 120);
  return useQuery({
    queryKey: ["search", q],
    queryFn: ({ signal }) => api.get<Food[]>(`/foods/search?q=${encodeURIComponent(q)}`, signal),
    enabled: q.length >= 2,
    placeholderData: keepPreviousData,
    gcTime: 60_000,
  });
}

// --- changes ---------------------------------------------------------------------------------

export type Portion = { food: Food; grams: number; meal: Meal };

export function useLogFoods() {
  const { mutate } = useMutation<unknown, Error, AddVars>({ mutationKey: ["log", "add"] });
  return (portions: Portion[], date: string, source: LogIn["source"]) => {
    const logged_at = loggedAt(date);
    const entries: LogEntry[] = portions.map(({ food, grams, meal }) => ({
      id: newId(),
      food_id: food.id,
      date,
      logged_at,
      meal,
      grams,
      description: food.description,
      source: source ?? "search",
      ...previewMacros(food, grams),
    }));
    const items: LogIn[] = entries.map((e) => ({
      id: e.id,
      food_id: e.food_id!,
      grams: e.grams!,
      date,
      meal: e.meal,
      logged_at,
      source,
    }));
    mutate({ entries, items });
  };
}

export function useQuickAdd() {
  const { mutate } = useMutation<unknown, Error, AddVars>({ mutationKey: ["log", "add"] });
  return (
    date: string,
    meal: Meal,
    values: { description: string; kcal: number; protein_g: number; carb_g: number; fat_g: number },
  ) => {
    const base = { id: newId(), date, meal, logged_at: loggedAt(date), ...values };
    mutate({ quick: base, entries: [{ ...base, food_id: null, grams: null, fiber_g: 0, source: "quick" }] });
  };
}

/** Put a deleted entry back (the toast's Undo). */
export function useRestoreEntry() {
  const { mutate } = useMutation<unknown, Error, AddVars>({ mutationKey: ["log", "add"] });
  return (old: LogEntry) => {
    const entry = { ...old, id: newId() };
    const { id, date, meal, logged_at, description, kcal, protein_g, carb_g, fat_g } = entry;
    if (entry.food_id && entry.grams) {
      mutate({
        entries: [entry],
        items: [{ id, date, meal, logged_at, food_id: entry.food_id, grams: entry.grams, source: "search" }],
      });
    } else {
      mutate({
        entries: [entry],
        quick: { id, date, meal, logged_at, description, kcal, protein_g, carb_g, fat_g },
      });
    }
  };
}

/** Log the same foods again on another day. */
export function useRepeatEntries() {
  const { mutate } = useMutation<unknown, Error, AddVars>({ mutationKey: ["log", "add"] });
  return (old: LogEntry[], date: string) => {
    const logged_at = loggedAt(date);
    const entries = old
      .filter((e) => e.food_id && e.grams)
      .map((e) => ({ ...e, id: newId(), date, logged_at, source: "meal" }));
    mutate({
      entries,
      items: entries.map(({ id, meal, food_id, grams }) => ({
        id,
        date,
        meal,
        logged_at,
        food_id: food_id!,
        grams: grams!,
        source: "meal",
      })),
    });
  };
}

/** Changes that haven't reached the server yet. */
export const usePendingCount = () =>
  useMutationState({
    filters: {
      status: "pending",
      predicate: (m) => QUEUED.includes(String(m.options.mutationKey?.[0])),
    },
  }).length;

export const useEditEntry = () => useMutation<unknown, Error, EditVars>({ mutationKey: ["log", "edit"] });
export const useDeleteEntry = () =>
  useMutation<unknown, Error, DeleteVars>({ mutationKey: ["log", "delete"] });
export const useWeighIn = () => useMutation<unknown, Error, WeighVars>({ mutationKey: ["weight"] });
/** Checking a supplement off is queued like a log entry, so it works offline. */
export const useTakeSupplement = () =>
  useMutation<unknown, Error, SupplementVars>({ mutationKey: ["supplement", "taken"] });

/** For changes that need a server answer, so they aren't queued offline. */
export function useAction<V, R>(fn: (v: V) => Promise<R>, refresh: string[]) {
  const client = useQueryClient();
  return useMutation<R, Error, V>({
    mutationFn: fn,
    onSuccess: () =>
      Promise.all(refresh.map((k) => client.invalidateQueries({ queryKey: [k] }))).then(() => {}),
  });
}

/** Backfilled days get midday, so time-of-day insights aren't skewed by when you caught up. */
function loggedAt(date: string): string {
  return date === isoDate() ? new Date().toISOString() : new Date(`${date}T12:00:00`).toISOString();
}

// --- browser ---------------------------------------------------------------------------------

export function useDebounced<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return settled;
}

function subscribeToDay(notify: () => void) {
  const t = setInterval(notify, 60_000);
  document.addEventListener("visibilitychange", notify);
  return () => {
    clearInterval(t);
    document.removeEventListener("visibilitychange", notify);
  };
}
/** Rolls over at midnight, and when the app is reopened the next morning. */
export const useToday = () => useSyncExternalStore(subscribeToDay, isoDate, () => "");

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (notify) => {
      const m = window.matchMedia(query);
      m.addEventListener("change", notify);
      return () => m.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}
export const useIsDesktop = () => useMedia("(min-width: 768px)");

export const useOnline = () =>
  useSyncExternalStore(
    (notify) => onlineManager.subscribe(notify),
    () => onlineManager.isOnline(),
    () => true,
  );
