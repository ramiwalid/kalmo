"""Energy targets and macro arithmetic. Pure functions, no I/O."""

from dataclasses import dataclass
from datetime import date

KCAL_PER_KG = 7700.0
KCAL_PROTEIN, KCAL_CARB, KCAL_FAT = 4.0, 4.0, 9.0

ACTIVITY_FACTOR = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "high": 1.725}
# No automated recommendation ever goes below these.
KCAL_FLOOR = {"female": 1200.0, "male": 1500.0}
MIN_FAT_PER_KG = 0.6


@dataclass(frozen=True)
class Macros:
    """`carb_g` is total carbohydrate; `fiber_g` is the part of it that is fibre."""

    kcal: float = 0.0
    protein_g: float = 0.0
    carb_g: float = 0.0
    fat_g: float = 0.0
    fiber_g: float = 0.0

    def __add__(self, o: "Macros") -> "Macros":
        return Macros(
            self.kcal + o.kcal,
            self.protein_g + o.protein_g,
            self.carb_g + o.carb_g,
            self.fat_g + o.fat_g,
            self.fiber_g + o.fiber_g,
        )

    def __sub__(self, o: "Macros") -> "Macros":
        return self + o.scaled(-1)

    def scaled(self, k: float) -> "Macros":
        return Macros(
            self.kcal * k, self.protein_g * k, self.carb_g * k, self.fat_g * k, self.fiber_g * k
        )

    def rounded(self) -> "Macros":
        return Macros(
            round(self.kcal),
            round(self.protein_g, 1),
            round(self.carb_g, 1),
            round(self.fat_g, 1),
            round(self.fiber_g, 1),
        )

    def net(self) -> "Macros":
        """Carbs counted without fibre. Calories are unchanged: labels already account for it."""
        return Macros(self.kcal, self.protein_g, self.carb_g - self.fiber_g, self.fat_g)


def from_grams(protein_g: float, carb_g: float, fat_g: float) -> Macros:
    """Targets someone typed in: calories follow from the grams (4/4/9)."""
    kcal = protein_g * KCAL_PROTEIN + carb_g * KCAL_CARB + fat_g * KCAL_FAT
    return Macros(round(kcal), protein_g, carb_g, fat_g)


def for_grams(per_100g: Macros, grams: float) -> Macros:
    return per_100g.scaled(grams / 100.0)


def age_on(birth_date: date, day: date) -> int:
    had_birthday = (day.month, day.day) >= (birth_date.month, birth_date.day)
    return day.year - birth_date.year - (0 if had_birthday else 1)


def formula_tdee(sex: str, weight_kg: float, height_cm: float, age: int, activity: str) -> float:
    """Mifflin-St Jeor x activity factor: the prior until real data takes over."""
    bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + (5 if sex == "male" else -161)
    return bmr * ACTIVITY_FACTOR[activity]


def target_kcal(tdee: float, weight_kg: float, rate_pct_per_week: float, sex: str) -> float:
    """Daily intake that produces the requested weekly rate, never below the floor."""
    daily_balance = rate_pct_per_week / 100 * weight_kg * KCAL_PER_KG / 7
    return max(KCAL_FLOOR[sex], round((tdee + daily_balance) / 10) * 10)


def split_macros(kcal: float, weight_kg: float, protein_per_kg: float) -> Macros:
    """Protein from bodyweight, fat at 25% of energy (with a floor), carbs get the rest."""
    protein = min(protein_per_kg * weight_kg, 0.40 * kcal / KCAL_PROTEIN)
    fat = max(0.25 * kcal / KCAL_FAT, MIN_FAT_PER_KG * weight_kg)
    fat = min(fat, (kcal - protein * KCAL_PROTEIN) / KCAL_FAT)
    carb = (kcal - protein * KCAL_PROTEIN - fat * KCAL_FAT) / KCAL_CARB
    return Macros(kcal, round(protein), round(max(0.0, carb)), round(fat))


def shift_kcal(base: Macros, delta: float, weight_kg: float) -> Macros:
    """Apply a kcal change to carbs first, then fat down to its floor. Protein is kept."""
    if delta >= 0:
        return Macros(
            base.kcal + delta, base.protein_g, round(base.carb_g + delta / KCAL_CARB), base.fat_g
        )
    cut = -delta
    from_carb = min(cut, base.carb_g * KCAL_CARB)
    fat_room = max(0.0, base.fat_g - MIN_FAT_PER_KG * weight_kg) * KCAL_FAT
    from_fat = min(cut - from_carb, fat_room)
    return Macros(
        base.kcal + delta,
        base.protein_g,
        round(base.carb_g - from_carb / KCAL_CARB),
        round(base.fat_g - from_fat / KCAL_FAT),
    )


def days_to_goal(weight_kg: float, goal_kg: float | None, daily_balance_kcal: float) -> int | None:
    """Days until the goal at the planned balance; None if there is no goal or no progress."""
    if goal_kg is None:
        return None
    needed = (goal_kg - weight_kg) * KCAL_PER_KG
    if abs(needed) < 0.1 * KCAL_PER_KG:
        return 0
    if needed * daily_balance_kcal <= 0 or abs(daily_balance_kcal) < 25:
        return None
    return round(needed / daily_balance_kcal)
