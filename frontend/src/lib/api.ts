import type { components } from "./api-types";

type S = components["schemas"];
export type Me = S["Me"];
export type Registration = S["Registration"];
export type Profile = S["ProfileOut"];
export type ProfileIn = S["ProfileIn"];
export type Food = S["FoodOut"];
export type Macros = S["MacrosOut"];
export type Day = S["DayOut"];
export type LogEntry = S["LogEntryOut"];
export type LogIn = S["LogIn"];
export type QuickAddIn = S["QuickAddIn"];
export type Meal = LogEntry["meal"];
export type Trends = S["TrendsOut"];
export type CheckIn = S["CheckInOut"];
export type Recovery = S["RecoveryOut"];
export type RecoveryOption = S["RecoveryOptionOut"];
export type Strategy = RecoveryOption["strategy"];
export type PantryItem = S["PantryOut"];
export type SolveIn = S["SolveIn"];
export type Solution = S["SolveOut"];
export type Insights = S["InsightsOut"];
export type SavedMeal = S["SavedMealOut"];
export type CustomFoodIn = S["CustomFoodIn"];
export type AssistantIn = S["AssistantIn"];
export type AssistantReply = S["AssistantOut"];
export type DraftItem = S["DraftItem"];
export type Supplement = S["SupplementOut"];
export type SupplementIn = S["SupplementIn"];
export type TargetsIn = S["TargetsIn"];
export type Portion = S["PortionOut"];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

function message(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    const { msg, loc } = detail[0] as { msg: string; loc?: (string | number)[] };
    const field = loc?.filter((p) => typeof p === "string" && p !== "body").at(-1);
    const text = msg.replace(/^Value error, /, "");
    return msg.startsWith("Value error") || !field
      ? text
      : `${String(field).replaceAll("_", " ")}: ${text.toLowerCase()}`;
  }
  return status >= 500 ? "The server had a problem. Try again in a moment." : "That didn't work.";
}

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  const res = await fetch(`/api${path}`, {
    method,
    signal,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data: unknown = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, message(res.status, data));
  return data as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => call<T>("GET", path, undefined, signal),
  post: <T>(path: string, body?: unknown) => call<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => call<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => call<T>("PATCH", path, body),
  delete: (path: string) => call<null>("DELETE", path),
};
