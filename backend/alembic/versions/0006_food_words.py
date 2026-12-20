"""store brands by whole words, and the spelling vocabulary precomputed

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A phrase like "lavash bread" walks most of the long tail's trigram index; on Neon, where
    # pages come over the network, that took up to a second. Whole words intersect in a few pages.
    op.create_index(
        "ix_foods_long_tail_words",
        "foods",
        [sa.text("to_tsvector('simple'::regconfig, search_text)")],
        postgresql_using="gin",
        postgresql_where=sa.text("long_tail"),
    )
    # Counting the words of 500k names took 3 s on every cold API start. ingest_usda refreshes it.
    op.execute("""
        CREATE MATERIALIZED VIEW food_words AS
        SELECT word, count(*)::int AS n
        FROM foods, unnest(string_to_array(search_text, ' ')) word
        WHERE owner_id IS NULL AND length(word) >= 4 AND word !~ '[0-9%]'
        GROUP BY word""")
    op.execute("CREATE UNIQUE INDEX ix_food_words_word ON food_words (word)")


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW food_words")
    op.drop_index("ix_foods_long_tail_words", table_name="foods")
