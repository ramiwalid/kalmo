from datetime import date, timedelta

from app.services.insights import Day, Meal, analyse

START = date(2026, 3, 2)  # a Monday


def make(i: int, over: bool = False, lunch_carbs: float = 90, protein: float = 160) -> Day:
    dinner = 1500 if over else 1000
    return Day(
        START + timedelta(days=i),
        2000,
        160,
        220,
        i % 2 == 0,
        [Meal(12.5, 950, protein / 2, lunch_carbs), Meal(20, dinner, protein / 2, 90)],
    )


def kinds(days: list[Day]) -> list[str]:
    return [i.kind for i in analyse(days)]


def test_low_carb_days_that_end_in_evening_overshoots() -> None:
    days = [make(i, over=i % 5 == 0, lunch_carbs=20 if i % 5 == 0 else 90) for i in range(25)]
    found = analyse(days)
    assert found[0].kind == "low_carb_evenings"
    assert "5 of the 5 days" in found[0].detail


def test_one_weekday_stands_out() -> None:
    days = [make(i, over=(START + timedelta(days=i)).weekday() == 4) for i in range(28)]
    assert "weekday" in kinds(days)
    assert "Fridays" in next(i.title for i in analyse(days) if i.kind == "weekday")


def test_protein_gap() -> None:
    assert "protein" in kinds([make(i, protein=100) for i in range(14)])


def test_steady_logging_is_reported_as_on_track_only() -> None:
    assert kinds([make(i) for i in range(21)]) == ["on_track"]


def test_random_overshoots_are_not_called_a_pattern() -> None:
    days = [make(i, over=i in (2, 9, 13)) for i in range(28)]
    assert not {"weekday", "day_type", "low_carb_evenings"} & set(kinds(days))


def test_too_few_days() -> None:
    assert analyse([make(i, over=True) for i in range(9)]) == []
