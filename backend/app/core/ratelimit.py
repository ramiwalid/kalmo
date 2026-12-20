"""Rate limits, counted in Postgres.

The host runs as many copies of the API as it likes and stops idle ones, so a count held in memory
would be neither shared nor kept. A window starts at the first use and lasts a fixed time.
"""

import hashlib
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

MINUTE, HOUR, DAY = 60, 3600, 86400

_COUNT = text("""
    INSERT INTO rate_limits AS r (key, used, resets_at)
    VALUES (:key, 1, now() + make_interval(secs => :seconds))
    ON CONFLICT (key) DO UPDATE SET
        used = CASE WHEN r.resets_at <= now() THEN 1 ELSE r.used + 1 END,
        resets_at = CASE WHEN r.resets_at <= now() THEN excluded.resets_at ELSE r.resets_at END
    RETURNING used, resets_at
""")
_TIDY = text("""
    DELETE FROM rate_limits WHERE key IN (
        SELECT key FROM rate_limits WHERE resets_at <= now() LIMIT 100 FOR UPDATE SKIP LOCKED)
""")


class Limiter:
    def __init__(self, name: str, seconds: int) -> None:
        self.name = name
        self.seconds = seconds

    def _key(self, who: str) -> str:
        # Hashed: people mistype, and sign-in attempts needn't leave a list of email addresses.
        return f"{self.name}:{hashlib.sha256(who.encode()).hexdigest()[:32]}"

    def _count(self, db: Session, who: str) -> tuple[int, datetime]:
        row = db.execute(_COUNT, {"key": self._key(who), "seconds": self.seconds}).one()
        db.commit()  # it counts even if the request then fails
        if row.used == 1:
            db.execute(_TIDY)
            db.commit()
        return row.used, row.resets_at

    def add(self, db: Session, who: str, limit: int) -> bool:
        """Count one use. False when that is over the limit."""
        return self._count(db, who)[0] <= limit

    def require(self, db: Session, who: str, limit: int, message: str) -> None:
        """Count one use, or answer 429 and say when to come back."""
        used, resets_at = self._count(db, who)
        if used > limit:
            wait = max(1, round((resets_at - datetime.now(UTC)).total_seconds()))
            raise HTTPException(429, message, headers={"Retry-After": str(wait)})

    def clear(self, db: Session, who: str) -> None:
        db.execute(text("DELETE FROM rate_limits WHERE key = :key"), {"key": self._key(who)})
        db.commit()


assistant_burst = Limiter("assistant-minute", MINUTE)
assistant_daily = Limiter("assistant-day", DAY)
login_attempts = Limiter("login", 15 * MINUTE)
signup_attempts = Limiter("signup", HOUR)
reset_requests = Limiter("reset", HOUR)
barcode_lookups = Limiter("barcode", HOUR)
