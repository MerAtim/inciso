"""Crea las normas, sus fragmentos y los vectores de cada fragmento (ADR-0007).

Revision ID: 0001
Revises:
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # pgvector viene en la imagen (ADR-0003), pero la extensión se activa por base.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "norms",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("portal_id", sa.Integer(), nullable=False),
        sa.Column("short_name", sa.String(length=40), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("text_sha256", sa.String(length=64), nullable=False),
        sa.Column("last_amendment_norm", sa.String(length=40), nullable=True),
        sa.Column("last_amendment_published_on", sa.Date(), nullable=True),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("text_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_norms_text_sha256_hex")),
        sa.CheckConstraint(
            "(last_amendment_norm IS NULL) = (last_amendment_published_on IS NULL)",
            name=op.f("ck_norms_last_amendment_complete"),
        ),
        sa.CheckConstraint("number > 0 AND portal_id > 0", name=op.f("ck_norms_ids_positive")),
        sa.CheckConstraint("year BETWEEN 1900 AND 2100", name=op.f("ck_norms_year_plausible")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_norms")),
        sa.UniqueConstraint("portal_id", name=op.f("uq_norms_portal_id")),
        sa.UniqueConstraint("short_name", name=op.f("uq_norms_short_name")),
    )
    op.create_table(
        "fragments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("norm_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("provision", sa.String(length=200), nullable=False),
        sa.Column("annex", sa.String(length=40), nullable=True),
        sa.Column(
            "incisos",
            postgresql.ARRAY(sa.String(length=10)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "headings", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "amendments",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(amendments) = 'array'", name=op.f("ck_fragments_amendments_is_array")
        ),
        sa.CheckConstraint(
            "text_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_fragments_text_sha256_hex")
        ),
        sa.CheckConstraint("char_length(text) > 0", name=op.f("ck_fragments_text_not_empty")),
        sa.CheckConstraint("position >= 0", name=op.f("ck_fragments_position_non_negative")),
        sa.ForeignKeyConstraint(
            ["norm_id"], ["norms.id"], name=op.f("fk_fragments_norm_id_norms"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fragments")),
        sa.UniqueConstraint("norm_id", "position", name=op.f("uq_fragments_norm_id_position")),
    )
    op.create_table(
        "fragment_embeddings",
        sa.Column("fragment_id", sa.BigInteger(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("dimensions", sa.SmallInteger(), nullable=False),
        sa.Column("embedding", VECTOR(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "dimensions BETWEEN 1 AND 4096", name=op.f("ck_fragment_embeddings_dimensions_range")
        ),
        sa.CheckConstraint(
            "vector_dims(embedding) = dimensions",
            name=op.f("ck_fragment_embeddings_embedding_matches_dimensions"),
        ),
        sa.ForeignKeyConstraint(
            ["fragment_id"],
            ["fragments.id"],
            name=op.f("fk_fragment_embeddings_fragment_id_fragments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("fragment_id", "model", name=op.f("pk_fragment_embeddings")),
    )


def downgrade() -> None:
    # La extensión no se borra: es de la base, no de esta migración, y otra podría usarla.
    op.drop_table("fragment_embeddings")
    op.drop_table("fragments")
    op.drop_table("norms")
