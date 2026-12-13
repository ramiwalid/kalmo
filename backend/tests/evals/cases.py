"""Messy real-world logs with gold answers.

Each expected item is (pattern the matched food must satisfy, gold kcal, asks), where `asks` says
whether the app should ask a question: the plausible readings differ by more than 75 kcal. Gold
kcal uses the default reading (cooked weight for meat and rice, a medium portion).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Expected:
    food: str  # case-insensitive regex on "<brand> <description>"
    kcal: float
    asks: bool = False


@dataclass(frozen=True)
class Case:
    text: str
    items: list[Expected]


E = Expected
CASES = [
    Case(
        "200g chicken breast, 250g jasmine rice, 1 tbsp olive oil",
        [E(r"chicken.*breast", 330, True), E(r"rice, white", 325, True), E(r"oil, olive", 119)],
    ),
    Case(
        "brekkie was 3 scrambled eggs n 2 slices sourdough",
        [E(r"egg.*scrambled", 273), E(r"bread.*(sourdough|french)", 174)],
    ),
    Case(
        "grabbed a chipotle chicken burrito bowl for lunch",
        [E(r"chipotle.*(burrito|bowl)", 665, True)],
    ),
    Case(
        "8 oz ribeye + baked potato w/ 2 tbsp sour cream",
        [E(r"beef.*rib", 646), E(r"potato", 161), E(r"cream.*sour|sour cream", 57)],
    ),
    Case(
        "protien shake: 2 scoops whey, 1 cup whole milk, 1 banana",
        [E(r"whey|protein powder", 218), E(r"milk, whole", 149), E(r"banana", 105)],
    ),
    Case(
        "half cup dry oats w blueberries (100g) and 1 tbsp honey",
        [E(r"oats?.*(dry|not fortified)", 152), E(r"blueberr", 57), E(r"^honey", 64)],
    ),
    Case(
        "6 oz cooked salmon with 150g roasted sweet potato",
        [E(r"salmon.*cooked", 350), E(r"sweet potato", 135)],
    ),
    Case("1/4 cup almonds and an apple", [E(r"almonds", 207), E(r"apple", 95)]),
    Case("turkey sandwhich on wheat w/ swiss and mayo", [E(r"turkey", 350, True)]),
    Case("150 grams lean ground beef 93/7 cooked", [E(r"beef, ground, 93", 314)]),
    Case(
        "2 cups popcorn and a can of coke",
        [E(r"^snacks, popcorn|popcorn.*air", 62), E(r"cola|coke|coca", 155)],
    ),
    Case(
        "300g 0% fat greek yogurt with 30g granola",
        [E(r"yogurt, greek.*nonfat|yogurt.*(nonfat|0%)", 177), E(r"granola", 140)],
    ),
    Case(
        "1 cup cooked quinoa, half an avocado, 2 cups spinach",
        [E(r"quinoa, cooked", 222), E(r"avocado", 161), E(r"spinach", 14)],
    ),
    Case(
        "dinner: 5oz shrimp, 2 oz dry pasta, 1/2 cup marinara",
        [E(r"shrimp", 140), E(r"pasta.*dry", 210), E(r"marinara|spaghetti", 65)],
    ),
    Case("costco hot dog", [E(r"^(fast foods, )?hot ?dog|frankfurter", 570, True)]),
    Case(
        "pb&j and a glass of 2% milk",
        [E(r"peanut butter.*jelly|jelly", 350, True), E(r"milk, reduced fat", 125, True)],
    ),
    Case("12 oz iced latte with oat milk", [E(r"coffee.*latte|latte.*coffee|cafe latte", 130)]),
    Case(
        "a few strawberries, 1 string cheese, handful of cashews",
        [
            E(r"strawberr", 12),
            E(r"cheese.*(mozzarella|string)|string", 80),
            E(r"cashew", 195, True),
        ],
    ),
    Case(
        "250ml orange juice, 2 rice cakes w/ 20g peanut butter",
        [E(r"orange juice", 112), E(r"rice cake", 70), E(r"peanut butter", 120)],
    ),
    Case(
        "big bowl of cheerios with skim milk",
        [E(r"cheerios", 130, True), E(r"milk, nonfat", 83, False)],
    ),
]

# Written after the rules were tuned on CASES and not tuned on since. Report this one.
HOLDOUT = [
    Case(
        "180g cod fillet baked, 200g boiled potatoes, 80g peas",
        [E(r"fish, cod", 189), E(r"potato", 174), E(r"peas", 65)],
    ),
    Case(
        "two fried eggs w/ 3 slices bacon and hash browns",
        [E(r"egg.*fried", 180), E(r"bacon", 161), E(r"hash ?brown", 220, True)],
    ),
    Case("chobani flip and a medium pear", [E(r"chobani.*flip", 200), E(r"pear", 101)]),
    Case(
        "140g raw chicken thigh, 60g uncooked brown rice, 1 tsp sesame oil",
        [E(r"chicken.*thigh.*raw", 169), E(r"rice, brown.*raw", 220), E(r"oil, sesame", 40)],
    ),
    Case(
        "quarter pounder with cheese and small fries",
        [E(r"quarter pounder.*cheese", 513), E(r"french fried|fries", 222)],
    ),
    Case("1 cup cottage cheese, 1 cup pineapple", [E(r"cottage", 183), E(r"pineapple", 82)]),
    Case(
        "tofu stir fry: 200g firm tofu, 1 cup broccoli, 2 tsp soy sauce",
        [E(r"tofu", 288), E(r"broccoli", 31), E(r"soy sauce", 6)],
    ),
    Case(
        "30g cheddar, 10 crackers, a glass of red wine",
        [E(r"cheddar", 121), E(r"cracker", 150, True), E(r"wine.*red", 125)],
    ),
    Case(
        "post workout: 1 scoop whey in water and 2 medjool dates",
        [E(r"whey|protein powder", 109), E(r"dates, medjool", 133)],
    ),
    Case(
        "lentil soup 2 cups with a slice of whole wheat bread",
        [E(r"soup.*lentil|lentil.*soup", 280), E(r"bread, whole-wheat", 81)],
    ),
]
