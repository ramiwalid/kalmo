import pytest

from app.services.nl_parser import parse
from app.services.spelling import distance
from app.services.text import prep_state, tokens
from app.services.units import to_grams


def brief(text: str) -> list[tuple[float | None, str | None, str]]:
    return [(i.quantity, i.unit, i.query) for i in parse(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "200g chicken breast, 1 tbsp olive oil",
            [(200, "g", "chicken breast"), (1, "tbsp", "olive oil")],
        ),
        ("1 1/2 cups of rice", [(1.5, "cup", "rice")]),
        ("½ cup blueberries", [(0.5, "cup", "blueberries")]),
        ("a dozen eggs", [(12, None, "eggs")]),
        ("half an avocado on a bagel", [(0.5, None, "avocado"), (1, None, "bagel")]),
        ("chicken breast (200 g)", [(200, "g", "chicken breast")]),
        ("mac and cheese and a beer", [(None, None, "mac and cheese"), (1, None, "beer")]),
        (
            "3 eggs n toast w/ butter",
            [(3, None, "eggs"), (None, None, "toast"), (None, None, "butter")],
        ),
        ("protein shake: 2 scoops whey, 1 banana", [(2, "scoop", "whey"), (1, None, "banana")]),
        ("quarter pounder", [(None, None, "quarter pounder")]),
        ("i had a bowl of oatmeal", [(1, "bowl", "oatmeal")]),
        ("", []),
        ("!!! 200", []),
    ],
)
def test_parse(text: str, expected: list[tuple[float | None, str | None, str]]) -> None:
    assert brief(text) == expected


def test_meal_and_prep_are_picked_up() -> None:
    items = parse("lunch: 150g raw salmon and grilled asparagus")
    assert [(i.meal, i.prep) for i in items] == [("lunch", "raw"), ("lunch", "cooked")]


def test_exact_units_have_no_range_and_vague_ones_do() -> None:
    exact = to_grams(6, "oz", portions=[])
    assert exact.low == exact.high == pytest.approx(170.1)
    bowl = to_grams(1, "bowl", portions=[("cup", 234)])
    assert bowl.low < bowl.value < bowl.high


def test_portion_matching() -> None:
    egg = [("large", 50.0), ("medium", 44.0)]
    assert to_grams(2, None, portions=egg, food_words=["egg"]).value == 100
    assert to_grams(2, "medium", portions=egg, food_words=["egg"]).value == 88
    assert to_grams(3, "strip", portions=[("slice", 11.5)], category="Pork Products").value == 34.5


def test_a_guessed_serving_is_not_multiplied() -> None:
    assert to_grams(10, None, portions=[("cup", 115)], food_words=["cracker"]).value <= 100


def test_prep_state() -> None:
    assert prep_state("Beans, black, mature seeds, cooked, boiled") == "cooked"
    assert prep_state("Pasta, dry, enriched") == "raw"
    assert prep_state("Nuts, almonds, dry roasted") is None
    assert prep_state("Quinoa, uncooked") == "raw"


def test_spelling_distance_and_singular() -> None:
    assert distance("chiken", "chicken", 2) == 1
    assert distance("yogrut", "yogurt", 2) == 1  # swapped letters
    assert distance("egg", "chicken", 2) == 3
    assert tokens("Strawberries, tomatoes & radishes") == ["strawberry", "tomato", "and", "radish"]
