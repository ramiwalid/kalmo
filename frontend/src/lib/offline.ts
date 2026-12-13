import { QueryClient, type Mutation, type QueryKey } from "@tanstack/react-query";
import { createAsyncStoragePersister } from "@tanstack/query-async-storage-persister";
import { del, get, set } from "idb-keyval";
import { toast } from "sonner";
import { api, ApiError, type Day, type LogEntry, type LogIn, type QuickAddIn } from "./api";

const WEEK = 7 * 24 * 60 * 60 * 1000;

export type AddVars = { entries: LogEntry[]; items?: LogIn[]; quick?: QuickAddIn };
export type EditVars = { entry: LogEntry; grams?: number; meal?: LogEntry["meal"] };
export type DeleteVars = { entry: LogEntry };
export type WeighVars = { date: string; weight_kg: number };

const total = (entries: LogEntry[], key: "kcal" | "protein_g" | "carb_g" | "fat_g") =>
  entries.reduce((sum, e) => sum + e[key], 0);

/** Show the result of a change immediately; the server's numbers replace these on refetch. */
function withEntries(day: Day, entries: LogEntry[]): Day {
  const consumed = {
    kcal: total(entries, "kcal"),
    protein_g: total(entries, "protein_g"),
    carb_g: total(entries, "carb_g"),
    fat_g: total(entries, "fat_g"),
  };
  const { target } = day;
  return {
    ...day,
    entries,
    consumed,
    remaining: {
      kcal: target.kcal - consumed.kcal,
      protein_g: target.protein_g - consumed.protein_g,
      carb_g: target.carb_g - consumed.carb_g,
      fat_g: target.fat_g - consumed.fat_g,
    },
  };
}

export function createClient(): QueryClient {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        gcTime: WEEK,
        retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
      },
      mutations: {
        gcTime: WEEK,
        retry: (count, error) => !(error instanceof ApiError) && count < 3,
        onError: (error) => {
          toast.error(error instanceof Error ? error.message : "That didn't work.");
        },
      },
    },
  });

  // Refetch what depends on the log, but not while another change is still on its way.
  const settle = (key: string) => {
    if (client.isMutating({ mutationKey: [key] }) > 1) return;
    void client.invalidateQueries({
      predicate: (q) => !["me", "search", "pantry"].includes(String(q.queryKey[0])),
    });
  };

  const patchDay = async (date: string, change: (entries: LogEntry[]) => LogEntry[]) => {
    const key: QueryKey = ["day", date];
    await client.cancelQueries({ queryKey: key });
    const before = client.getQueryData<Day>(key);
    if (before) client.setQueryData<Day>(key, withEntries(before, change(before.entries)));
    return { key, before };
  };
  type Context = Awaited<ReturnType<typeof patchDay>>;
  const undo = (error: Error, _: unknown, context: unknown) => {
    const c = context as Context | undefined;
    if (c?.before) client.setQueryData(c.key, c.before);
    toast.error(error.message);
  };

  // Registered as defaults, so a change made offline can still be sent after the app restarts.
  // One scope: an edit never overtakes the add it depends on.
  const scope = { id: "log" };
  // A meal is never dropped because the connection or the server went away. Only a real refusal
  // (4xx), or a server error that keeps repeating, gives up and undoes the change.
  const retry = (count: number, error: Error) =>
    !(error instanceof ApiError) || error.status > 500 || (error.status === 500 && count < 5);
  const keep = { retry, retryDelay: (n: number) => Math.min(1000 * 2 ** n, 30_000) };
  client.setMutationDefaults(["log", "add"], {
    scope,
    ...keep,
    mutationFn: (v: AddVars) => (v.quick ? api.post("/log/quick", v.quick) : api.post("/log", v.items)),
    onMutate: (v: AddVars) => patchDay(v.entries[0].date, (all) => [...all, ...v.entries]),
    onError: undo,
    onSettled: () => settle("log"),
  });
  client.setMutationDefaults(["log", "edit"], {
    scope,
    ...keep,
    mutationFn: ({ entry, grams, meal }: EditVars) => api.patch(`/log/${entry.id}`, { grams, meal }),
    onMutate: ({ entry, grams, meal }: EditVars) =>
      patchDay(entry.date, (all) =>
        all.map((e) => {
          if (e.id !== entry.id) return e;
          const k = grams && e.grams ? grams / e.grams : 1;
          return {
            ...e,
            meal: meal ?? e.meal,
            grams: grams ?? e.grams,
            kcal: e.kcal * k,
            protein_g: e.protein_g * k,
            carb_g: e.carb_g * k,
            fat_g: e.fat_g * k,
          };
        }),
      ),
    onError: undo,
    onSettled: () => settle("log"),
  });
  client.setMutationDefaults(["log", "delete"], {
    scope,
    ...keep,
    mutationFn: ({ entry }: DeleteVars) =>
      api.delete(`/log/${entry.id}`).catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 404) return null; // already gone
        throw e;
      }),
    onMutate: ({ entry }: DeleteVars) => patchDay(entry.date, (all) => all.filter((e) => e.id !== entry.id)),
    onError: undo,
    onSettled: () => settle("log"),
  });
  client.setMutationDefaults(["weight"], {
    ...keep,
    mutationFn: (v: WeighVars) => api.put("/weights", v),
    onSettled: () => settle("weight"),
  });
  return client;
}

const STORE_KEY = "fitness-cache";
export const persister = createAsyncStoragePersister({
  key: STORE_KEY,
  throttleTime: 200, // a meal is safe on disk this long after it is logged
  storage: {
    getItem: async (k) => (await get<string>(k)) ?? null,
    setItem: (k, v) => set(k, v),
    removeItem: (k) => del(k),
  },
});
export const persistOptions = {
  persister,
  maxAge: WEEK,
  buster: "1", // bump when a cached response shape changes
  dehydrateOptions: {
    shouldDehydrateQuery: (q: { queryKey: QueryKey; state: { status: string } }) =>
      q.state.status === "success" && q.queryKey[0] !== "search",
    shouldDehydrateMutation: (m: Mutation) =>
      m.state.status === "pending" && ["log", "weight"].includes(String(m.options.mutationKey?.[0])),
  },
};

/** Send whatever was still waiting when the app was last closed. */
export async function resume(client: QueryClient): Promise<void> {
  const waiting = client
    .getMutationCache()
    .getAll()
    .filter((m) => m.state.status === "pending");
  await Promise.allSettled(waiting.map((m) => m.continue()));
  // The restored data can be older than what the server has, even when it looks fresh.
  await client.invalidateQueries();
}

/** On sign-out or account switch nothing of the previous user may remain on the device. */
export async function forget(client: QueryClient): Promise<void> {
  client.clear();
  await persister.removeClient();
}
