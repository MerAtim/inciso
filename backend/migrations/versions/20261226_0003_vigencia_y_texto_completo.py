"""Agrega a los fragmentos la vigencia y el índice de texto completo en español.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSVECTOR

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Copiados de tables.py a propósito: una migración describe un momento fijo del esquema.
JOIN_HEADINGS = "inciso_join_headings"
SEARCH_VECTOR = (
    f"setweight(to_tsvector('spanish'::regconfig, {JOIN_HEADINGS}(headings)), 'A') || "
    "setweight(to_tsvector('spanish'::regconfig, text), 'B')"
)


def upgrade() -> None:
    # Con texto, array_to_string no depende de la configuración: declararla IMMUTABLE es
    # correcto y permite usarla en la columna calculada.
    op.execute(
        f"CREATE FUNCTION {JOIN_HEADINGS}(headings text[]) RETURNS text"
        " LANGUAGE sql IMMUTABLE PARALLEL SAFE"
        " RETURN array_to_string(headings, ' ')"
    )
    # La vigencia la decide la aplicación. Los fragmentos ya guardados quedan como vigentes,
    # y como la huella de los fragmentos ahora incluye la vigencia, la próxima ingesta los
    # rehace con el valor correcto. El valor por defecto se quita apenas se usa.
    op.add_column(
        "fragments",
        sa.Column("in_force", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.alter_column("fragments", "in_force", server_default=None)
    op.add_column(
        "fragments",
        sa.Column(
            "search_vector",
            TSVECTOR(),
            sa.Computed(SEARCH_VECTOR, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_fragments_search_vector"),
        "fragments",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_fragments_search_vector"), table_name="fragments")
    op.drop_column("fragments", "search_vector")
    op.drop_column("fragments", "in_force")
    op.execute(f"DROP FUNCTION {JOIN_HEADINGS}(text[])")
