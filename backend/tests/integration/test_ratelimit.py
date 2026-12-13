from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app.core.db import SessionLocal
from app.core.ratelimit import Limiter

limiter = Limiter("test", 60)


def expire() -> None:
    with SessionLocal() as db:
        db.execute(text("UPDATE rate_limits SET resets_at = now() - interval '1 second'"))
        db.commit()


def test_counts_up_to_the_limit_then_starts_over() -> None:
    with SessionLocal() as db:
        assert [limiter.add(db, "a", 2) for _ in range(3)] == [True, True, False]
        assert limiter.add(db, "b", 2)  # someone else
        assert Limiter("other", 60).add(db, "a", 2)  # something else
        expire()
        assert limiter.add(db, "a", 2)


def test_says_when_to_come_back() -> None:
    with SessionLocal() as db:
        limiter.require(db, "a", 1, "slow down")
        with pytest.raises(HTTPException) as e:
            limiter.require(db, "a", 1, "slow down")
    assert e.value.status_code == 429
    assert 55 <= int((e.value.headers or {})["Retry-After"]) <= 60


def test_copies_of_the_api_share_one_count() -> None:
    def use(_: int) -> bool:
        with SessionLocal() as db:
            return limiter.add(db, "shared", 10)

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(use, range(30))) == 10


def test_expired_counts_are_tidied_and_no_email_is_kept() -> None:
    with SessionLocal() as db:
        limiter.add(db, "someone@example.com", 1)
        assert "someone" not in str(db.execute(text("SELECT key FROM rate_limits")).all())
        expire()
        limiter.add(db, "another", 1)
        assert db.execute(text("SELECT count(*) FROM rate_limits")).scalar() == 1
