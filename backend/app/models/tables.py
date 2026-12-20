import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

EMBEDDING_DIM = 384


class RateLimit(Base):
    """Uses of a limited action in the current window. Written by core/ratelimit.py."""

    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    used: Mapped[int]
    resets_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    profile: Mapped["Profile | None"] = relationship(back_populates="user", lazy="joined")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(lazy="joined")


class PasswordReset(Base):
    """An emailed link that hasn't been used. Only a hash of its secret is stored."""

    __tablename__ = "password_resets"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    sex: Mapped[str] = mapped_column(Text)
    birth_date: Mapped[date] = mapped_column(Date)
    height_cm: Mapped[float]
    activity: Mapped[str] = mapped_column(Text)
    goal: Mapped[str] = mapped_column(Text)
    # Signed % of bodyweight per week: -0.7 is a cut, +0.25 a lean bulk.
    target_rate_pct: Mapped[float]
    goal_weight_kg: Mapped[float | None]
    protein_per_kg: Mapped[float]
    # 0 = Monday, matching date.weekday()
    training_days: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    units: Mapped[str] = mapped_column(Text, default="metric")
    timezone: Mapped[str] = mapped_column(Text, default="UTC")
    # auto: targets follow the profile and the weekly check-in. custom: the user's own numbers,
    # which nothing changes until they do.
    target_mode: Mapped[str] = mapped_column(Text, default="auto", server_default="auto")
    # Count carbs minus fibre. Off unless the user turns it on.
    net_carbs: Mapped[bool] = mapped_column(default=False, server_default="false")
    user: Mapped[User] = relationship(back_populates="profile")


class Target(Base):
    """Base daily targets; the row with the latest effective_from <= day applies."""

    __tablename__ = "targets"
    __table_args__ = (UniqueConstraint("user_id", "effective_from"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    effective_from: Mapped[date] = mapped_column(Date)
    kcal: Mapped[float]
    protein_g: Mapped[float]
    carb_g: Mapped[float]
    fat_g: Mapped[float]
    source: Mapped[str] = mapped_column(Text)  # profile | checkin | custom


class CheckIn(Base):
    __tablename__ = "check_ins"
    __table_args__ = (UniqueConstraint("user_id", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    tdee_kcal: Mapped[float]
    delta_kcal: Mapped[float]
    accepted: Mapped[bool]


class Food(Base):
    """Two tiers. Generic foods, popular brands, scans and the user's own are searched by words and
    by meaning. The long tail of branded foods (store brands, small bakeries: most of the rows)
    is only reached by its words: whole words for a phrase, and for a single word or a typo an
    index that returns the closest few directly, so a common word like "bread" stays fast and
    generic foods aren't crowded out."""

    __tablename__ = "foods"
    __table_args__ = (
        Index("ix_foods_description", "description"),
        Index(
            "ix_foods_search_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
            postgresql_where=text("NOT long_tail"),
        ),
        Index(
            "ix_foods_long_tail_words",
            text("to_tsvector('simple'::regconfig, search_text)"),
            postgresql_using="gin",
            postgresql_where=text("long_tail"),
        ),
        Index(
            "ix_foods_long_tail_trgm",
            "search_text",
            postgresql_using="gist",
            postgresql_ops={"search_text": "gist_trgm_ops"},
            postgresql_where=text("long_tail"),
        ),
        Index(
            "ix_foods_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "halfvec_cosine_ops"},
            postgresql_where=text("NOT long_tail"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fdc_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # foundation | sr_legacy | branded (USDA) | off (Open Food Facts, by barcode) | custom
    source: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    prep_state: Mapped[str | None] = mapped_column(Text)  # raw | cooked
    kcal: Mapped[float]  # all nutrients are per 100 g
    protein_g: Mapped[float]
    carb_g: Mapped[float]
    fat_g: Mapped[float]
    fiber_g: Mapped[float | None]
    search_text: Mapped[str] = mapped_column(Text)
    # Half precision: the ranking is the same and the long tail fits in half the space.
    embedding: Mapped[Any | None] = mapped_column(HALFVEC(EMBEDDING_DIM), deferred=True)
    long_tail: Mapped[bool] = mapped_column(default=False, server_default="false")
    portions: Mapped[list["FoodPortion"]] = relationship(
        lazy="selectin", order_by="FoodPortion.seq", cascade="all, delete-orphan"
    )


class FoodPortion(Base):
    __tablename__ = "food_portions"

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(default=0)
    label: Mapped[str] = mapped_column(Text)  # grams are for ONE of this label
    grams: Mapped[float]


class FoodBarcode(Base):
    """A product's barcode, without leading zeros so UPC-A, EAN-13 and GTIN-14 forms agree."""

    __tablename__ = "food_barcodes"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    food_id: Mapped[int] = mapped_column(
        ForeignKey("foods.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class LogEntry(Base):
    __tablename__ = "log_entries"
    __table_args__ = (
        Index("ix_log_user_date", "user_id", "date"),
        Index("ix_log_user_food", "user_id", "food_id"),
        CheckConstraint("kcal >= 0"),
    )

    # Client-generated, so an offline retry is idempotent.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    food_id: Mapped[int | None] = mapped_column(ForeignKey("foods.id", ondelete="SET NULL"))
    date: Mapped[date] = mapped_column(Date)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    meal: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    grams: Mapped[float | None]
    # Snapshot: history must not change when a food is edited or re-ingested.
    kcal: Mapped[float]
    protein_g: Mapped[float]
    carb_g: Mapped[float]
    fat_g: Mapped[float]
    fiber_g: Mapped[float] = mapped_column(default=0.0, server_default="0")
    source: Mapped[str] = mapped_column(Text)  # search | assistant | solver | meal | quick


class SavedMeal(Base):
    __tablename__ = "saved_meals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(Text)
    items: Mapped[list["SavedMealItem"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )


class SavedMealItem(Base):
    __tablename__ = "saved_meal_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[int] = mapped_column(
        ForeignKey("saved_meals.id", ondelete="CASCADE"), index=True
    )
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"))
    grams: Mapped[float]
    food: Mapped[Food] = relationship(lazy="joined")


class WeighIn(Base):
    __tablename__ = "weigh_ins"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    weight_kg: Mapped[float]


class PantryItem(Base):
    __tablename__ = "pantry_items"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    food_id: Mapped[int] = mapped_column(
        ForeignKey("foods.id", ondelete="CASCADE"), primary_key=True
    )
    min_g: Mapped[float]
    max_g: Mapped[float]
    food: Mapped[Food] = relationship(lazy="joined")


class RebalancePlan(Base):
    """One recovery plan per overshoot day. `deltas` maps ISO date -> kcal change."""

    __tablename__ = "rebalance_plans"
    __table_args__ = (UniqueConstraint("user_id", "source_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source_date: Mapped[date] = mapped_column(Date)
    strategy: Mapped[str] = mapped_column(Text)
    surplus_kcal: Mapped[float]
    residual_kcal: Mapped[float]
    deltas: Mapped[dict[str, float]] = mapped_column(JSONB)


class Supplement(Base):
    __tablename__ = "supplements"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(Text)
    dose: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SupplementTaken(Base):
    """One row per supplement per day it was checked off."""

    __tablename__ = "supplement_taken"

    supplement_id: Mapped[int] = mapped_column(
        ForeignKey("supplements.id", ondelete="CASCADE"), primary_key=True
    )
    date: Mapped[date] = mapped_column(Date, primary_key=True)
