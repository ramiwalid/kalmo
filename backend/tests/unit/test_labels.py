import pytest

from app.services import barcodes, labels
from app.services.nutrition import Macros, from_grams


def test_plausible_rejects_typos_but_accepts_fibre_and_sugar_alcohols() -> None:
    assert labels.plausible(265, 9, 49, 3.2)  # bread
    assert labels.plausible(200, 20, 50, 5)  # protein bar, sugar alcohols: below Atwater
    assert not labels.plausible(2650, 9, 49, 3.2)  # kcal typed per serving x 10
    assert not labels.plausible(100, 60, 60, 0)  # more than 100 g of macros
    assert not labels.plausible(50, -1, 5, 0)


@pytest.mark.parametrize(
    ("grams", "household", "expected"),
    [
        (56, "2 slices", [("serving (2 slices)", 56), ("slices", 28)]),
        (240, "1 cup (240 ml)", [("serving (1 cup)", 240), ("cup", 240)]),
        (28, "1 oz (28g)", [("serving", 28)]),
        (30, "", [("serving", 30)]),
        (85, "1/2 bar", [("serving (1/2 bar)", 85), ("bar", 170)]),
        (0, "1 bar", []),
        (5000, "1 tub", []),
    ],
)
def test_serving_portions(grams: float, household: str, expected: list[tuple[str, float]]) -> None:
    assert labels.serving_portions(grams, household) == expected


def test_barcode_spellings_agree() -> None:
    assert (
        barcodes.normalize("0012345678905") == barcodes.normalize("012345678905") == "12345678905"
    )
    assert barcodes.normalize(" 4006381333931 ") == "4006381333931"


def _answer(**nutriments: object) -> dict[str, object]:
    return {
        "status": 1,
        "product": {
            "product_name": "Lavash Bread",
            "brands": "Toufayan, Other",
            "serving_quantity": "57",
            "serving_size": "1 piece (57 g)",
            "nutriments": nutriments,
        },
    }


def test_open_food_facts_product() -> None:
    p = barcodes.parse(
        _answer(
            **{
                "energy-kcal_100g": 263,
                "proteins_100g": 8.8,
                "carbohydrates_100g": 52.6,
                "fat_100g": 1.8,
                "fiber_100g": 2.1,
            }
        )
    )
    assert p is not None
    assert (p.name, p.brand, p.kcal, p.fiber_g) == ("Lavash Bread", "Toufayan", 263, 2.1)
    assert p.portions == [("serving (1 piece)", 57), ("piece", 57)]


def test_open_food_facts_energy_in_kilojoules_only() -> None:
    p = barcodes.parse(
        _answer(energy_100g=1100, proteins_100g=8.8, carbohydrates_100g=52.6, fat_100g=1.8)
    )
    assert p is not None and p.kcal == pytest.approx(262.9, abs=0.1)


@pytest.mark.parametrize(
    "answer",
    [
        {"status": 0, "status_verbose": "product not found"},
        _answer(proteins_100g=8.8, carbohydrates_100g=52.6, fat_100g=1.8),  # no energy
        _answer(
            **{
                "energy-kcal_100g": 2630,
                "proteins_100g": 8.8,
                "carbohydrates_100g": 52.6,
                "fat_100g": 1.8,
            }
        ),
        _answer(
            **{"energy-kcal_100g": "", "proteins_100g": "x", "carbohydrates_100g": 1, "fat_100g": 1}
        ),
    ],
)
def test_open_food_facts_untrusted_answers(answer: dict[str, object]) -> None:
    assert barcodes.parse(answer) is None


def test_net_carbs_and_typed_in_targets() -> None:
    eaten = Macros(500, 30, 60, 10, 12) + Macros(100, 5, 10, 2, 3)
    assert eaten.net() == Macros(600, 35, 55, 12, 0)
    left = Macros(2000, 150, 200, 60) - eaten
    assert left.net().carb_g == 200 - (70 - 15)  # target counts net carbs
    assert from_grams(180, 200, 60) == Macros(2060, 180, 200, 60)
