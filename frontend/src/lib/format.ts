import type { Food, Macros, Meal, Strategy } from "./api";

const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const tenth = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });

export const n0 = (x: number) => whole.format(Object.is(Math.round(x), -0) ? 0 : x);
export const n1 = (x: number) => tenth.format(x);
export const signed = (x: number, f = n0) => (x > 0 ? "+" : x < 0 ? "−" : "") + f(Math.abs(x));

// --- dates: "YYYY-MM-DD" strings in the user's own timezone ----------------------------------

export function isoDate(d: Date = new Date()): string {
  const two = (x: number) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}
export const parseDate = (iso: string) => new Date(`${iso}T12:00:00`);
export function addDays(iso: string, days: number): string {
  const d = parseDate(iso);
  d.setDate(d.getDate() + days);
  return isoDate(d);
}
export const fmtDate = (iso: string, o: Intl.DateTimeFormatOptions) =>
  parseDate(iso).toLocaleDateString("en-US", o);
export const shortDate = (iso: string) => fmtDate(iso, { month: "short", day: "numeric" });
export function dayName(iso: string, today: string): string {
  if (iso === today) return "Today";
  if (iso === addDays(today, -1)) return "Yesterday";
  if (iso === addDays(today, 1)) return "Tomorrow";
  return fmtDate(iso, { weekday: "long" });
}

// --- weight ----------------------------------------------------------------------------------

export type Units = "metric" | "imperial";
export const LB = 2.20462;
export const weightUnit = (u: Units) => (u === "imperial" ? "lb" : "kg");
export const toDisplay = (kg: number, u: Units) => (u === "imperial" ? kg * LB : kg);
export const toKg = (x: number, u: Units) => (u === "imperial" ? x / LB : x);

// --- food ------------------------------------------------------------------------------------

export const MEALS: Meal[] = ["breakfast", "lunch", "dinner", "snack"];
export const MEAL_LABEL: Record<Meal, string> = {
  breakfast: "Breakfast",
  lunch: "Lunch",
  dinner: "Dinner",
  snack: "Snacks",
};
export function mealNow(d = new Date()): Meal {
  const h = d.getHours();
  if (h < 11) return "breakfast";
  if (h < 15) return "lunch";
  return h >= 17 && h < 22 ? "dinner" : "snack";
}

/** Only for instant previews. The server recomputes everything it stores. */
export function previewMacros(food: Food, grams: number): Macros {
  const k = grams / 100;
  return {
    kcal: food.kcal * k,
    protein_g: food.protein_g * k,
    carb_g: food.carb_g * k,
    fat_g: food.fat_g * k,
  };
}
export const sumMacros = (all: Macros[]): Macros =>
  all.reduce(
    (a, b) => ({
      kcal: a.kcal + b.kcal,
      protein_g: a.protein_g + b.protein_g,
      carb_g: a.carb_g + b.carb_g,
      fat_g: a.fat_g + b.fat_g,
    }),
    { kcal: 0, protein_g: 0, carb_g: 0, fat_g: 0 },
  );

const NOISE = [
  /separable lean (only|and fat),? ?/gi,
  /trimmed to [\d/]+" fat,? ?/gi,
  /with added vitamin a and vitamin d/gi,
  /\(includes? [^)]*\)/gi,
  /, (commercially prepared|all commercial varieties|year round average|salad or cooking|fluid)/gi,
  /^(beverages|cereals|snacks|nuts|fish|crustaceans|alcoholic beverage|spices|fast foods?|pizza chain), /i,
];
const BIRD = /^(chicken|turkey), (broilers? or fryers?|all classes),? ?/i;

/** USDA names are written for a database. Trim them for reading; the full name stays in details. */
export function foodName(description: string, brand?: string | null): string {
  let s = description.replace(BIRD, "$1 ");
  for (const pattern of NOISE) s = s.replace(pattern, "");
  s = s
    .replace(/\s*,\s*$/, "")
    .replace(/\s+/g, " ")
    .trim();
  s = s.charAt(0).toUpperCase() + s.slice(1);
  return brand && !s.toLowerCase().includes(brand.toLowerCase()) ? `${brand} ${s}` : s;
}

export const STRATEGY: Record<Strategy, { title: string; blurb: string }> = {
  even_spread: { title: "Even spread", blurb: "Trim a little from every remaining day" },
  rest_day_pull: { title: "Rest-day pull", blurb: "Trim rest days only, training days stay put" },
  absorb: { title: "Absorb and shift", blurb: "Keep every target, move the goal date" },
};
