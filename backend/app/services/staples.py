"""What people mean by an unqualified everyday food name.

Ranking alone can't know that "milk" isn't sheep's milk. Each line is
    names | USDA description as eaten | USDA description raw or dry (if weighed that way)
Descriptions must match `foods.description` exactly; tests/integration checks that they do.
"""

from dataclasses import dataclass

from app.services.text import tokens

_TABLE = """
chicken breast, chicken, grilled chicken, chicken breasts, grilled chicken breast | Chicken, broilers or fryers, breast, meat only, cooked, roasted | Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw
chicken thigh, chicken thighs | Chicken, broilers or fryers, thigh, meat only, cooked, roasted | Chicken, broilers or fryers, dark meat, thigh, meat only, raw
ground turkey, turkey mince | Turkey, ground, 93% lean, 7% fat, pan-broiled crumbles | Turkey, ground, 93% lean, 7% fat, raw
ground beef, beef mince, minced beef, mince, hamburger meat | Beef, ground, 85% lean meat / 15% fat, crumbles, cooked, pan-browned | Beef, ground, 85% lean meat / 15% fat, raw
lean ground beef, lean beef mince, extra lean ground beef | Beef, ground, 93% lean meat / 7% fat, crumbles, cooked, pan-browned | Beef, ground, 93% lean meat / 7% fat, raw
steak, sirloin, sirloin steak, beef steak | Beef, top sirloin, steak, separable lean only, trimmed to 0" fat, choice, cooked, broiled | Beef, top sirloin steak, raw
salmon, salmon fillet, atlantic salmon | Fish, salmon, Atlantic, farmed, cooked, dry heat | Fish, salmon, Atlantic, farmed, raw
cod, cod fillet, white fish | Fish, cod, Atlantic, cooked, dry heat | Fish, cod, Atlantic, raw
shrimp, prawns | Crustaceans, shrimp, cooked | Crustaceans, shrimp, raw
tuna, canned tuna, tuna can, can tuna | Fish, tuna, light, canned in water, drained solids |
bacon | Pork, cured, bacon, pre-sliced, cooked, pan-fried | Pork, cured, bacon, unprepared
rice, white rice, jasmine rice, basmati rice | Rice, white, long-grain, regular, enriched, cooked | Rice, white, long-grain, regular, raw, enriched
brown rice | Rice, brown, long-grain, cooked | Rice, brown, long-grain, raw
pasta, spaghetti, penne, noodles, macaroni | Pasta, cooked, enriched, without added salt | Pasta, dry, enriched
quinoa | Quinoa, cooked | Quinoa, uncooked
oats, oatmeal, porridge, rolled oats | Cereals, oats, regular and quick, unenriched, cooked with water (includes boiling and microwaving), without salt | Cereals, oats, regular and quick, not fortified, dry
lentils | Lentils, mature seeds, cooked, boiled, without salt | Lentils, raw
black beans | Beans, black, mature seeds, cooked, boiled, without salt | Beans, black, mature seeds, raw
chickpeas, garbanzo beans | Chickpeas (garbanzo beans, bengal gram), mature seeds, canned, drained solids | Chickpeas (garbanzo beans, bengal gram), mature seeds, raw
potato, potatoes, baked potato, white potato | Potatoes, baked, flesh and skin, without salt | Potatoes, flesh and skin, raw
sweet potato, sweet potatoes | Sweet potato, cooked, baked in skin, flesh, without salt | Sweet potato, raw, unprepared
egg, eggs, whole egg, whole eggs | Egg, whole, raw, fresh |
egg white, egg whites | Egg, white, raw, fresh |
scrambled eggs, scrambled egg | Egg, whole, cooked, scrambled |
fried egg, fried eggs | Egg, whole, cooked, fried |
boiled egg, boiled eggs, hard boiled egg, hard boiled eggs | Egg, whole, cooked, hard-boiled |
milk, 2% milk, semi skimmed milk | Milk, reduced fat, fluid, 2% milkfat, with added vitamin A and vitamin D |
whole milk | Milk, whole, 3.25% milkfat, with added vitamin D |
skim milk, skimmed milk, nonfat milk, fat free milk | Milk, nonfat, fluid, with added vitamin A and vitamin D (fat free or skim) |
almond milk | Beverages, almond milk, unsweetened, shelf stable |
greek yogurt, greek yoghurt, nonfat greek yogurt, 0% greek yogurt, 0% fat greek yogurt, fat free greek yogurt, plain greek yogurt | Yogurt, Greek, plain, nonfat |
cottage cheese | Cheese, cottage, lowfat, 2% milkfat |
cheddar, cheese, cheddar cheese | Cheese, cheddar |
mozzarella, mozzarella cheese | Cheese, mozzarella, low moisture, part-skim |
whey, whey protein, protein powder, whey protein powder, whey powder | Beverages, Protein powder whey based |
butter | Butter, salted |
olive oil, evoo, extra virgin olive oil | Oil, olive, salad or cooking |
peanut butter, pb | Peanut butter, smooth style, with salt |
almonds | Nuts, almonds |
bread, white bread, toast | Bread, white, commercially prepared |
wheat bread, whole wheat bread, wheat toast | Bread, whole-wheat, commercially prepared |
bagel, plain bagel | Bagels, plain, enriched, with calcium propionate (includes onion, poppy, sesame) |
tortilla, flour tortilla, wrap | Tortillas, ready-to-bake or -fry, flour, refrigerated |
tofu | Tofu, raw, firm, prepared with calcium sulfate |
banana, bananas | Bananas, raw |
apple, apples | Apples, raw, with skin |
orange, oranges | Oranges, raw, all commercial varieties |
strawberries | Strawberries, raw |
blueberries | Blueberries, raw |
avocado, avocados | Avocados, raw, all commercial varieties |
tomato, tomatoes | Tomatoes, red, ripe, raw, year round average |
onion, onions | Onions, raw |
carrots, carrot | Carrots, raw |
bell pepper, red pepper, peppers | Peppers, sweet, red, raw |
green beans | Beans, snap, green, raw |
honey | Honey |
ketchup | Catsup |
mayo, mayonnaise | Salad dressing, mayonnaise, regular |
cream cheese | Cheese, cream |
coffee, black coffee | Beverages, coffee, brewed, prepared with tap water |
coke, cola | Beverages, carbonated, cola, regular |
fries, french fries, chips and fries | Fast foods, potato, french fried in vegetable oil |
pizza, cheese pizza, slice of pizza, pizza slice | Fast Food, Pizza Chain, 14" pizza, cheese topping, regular crust |
pepperoni pizza | Fast Food, Pizza Chain, 14" pizza, pepperoni topping, regular crust |
marinara, marinara sauce, tomato sauce, pasta sauce | Sauce, pasta, spaghetti/marinara, ready-to-serve |
ranch, ranch dressing | Salad dressing, ranch dressing, regular |
popcorn | Snacks, popcorn, air-popped |
sour cream | Cream, sour, cultured |
rice cakes, rice cake | Snacks, rice cakes, brown rice, plain, unsalted |
granola | Cereals ready-to-eat, granola, homemade |
orange juice, oj | Orange juice, raw |
ribeye, ribeye steak, rib eye, rib eye steak | Beef, rib eye steak, boneless, lip off, separable lean and fat, trimmed to 0" fat, choice, cooked, grilled | Beef, ribeye, steak, boneless, choice, raw
ice cream, vanilla ice cream | Ice creams, vanilla |
burger, hamburger | Fast foods, hamburger; single, large patty; with condiments, vegetables and mayonnaise |
salad, side salad, green salad, garden salad, house salad | Lettuce, green leaf, raw |
beer | Alcoholic beverage, beer, regular, all |
wine, red wine | Alcoholic beverage, wine, table, red |
"""


@dataclass(frozen=True)
class Staple:
    eaten: str
    raw: str | None


def _key(name: str) -> str:
    return " ".join(sorted(tokens(name)))


def _parse() -> dict[str, Staple]:
    table = {}
    for line in _TABLE.strip().splitlines():
        names, eaten, raw = (part.strip() for part in line.split("|"))
        for name in names.split(","):
            table[_key(name)] = Staple(eaten, raw or None)
    return table


STAPLES = _parse()


def staple_for(query: str) -> Staple | None:
    return STAPLES.get(_key(query))
