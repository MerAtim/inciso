"""Agrega a las normas la huella de sus fragmentos (ADR-0007).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# La huella la calcula la aplicación, así que las normas ya guardadas no pueden completarla
# acá. Reciben una huella que nunca coincide (64 ceros): la próxima ingesta las ve como
# cambiadas y rehace sus fragmentos. El valor por defecto se quita apenas se usa.
_PLACEHOLDER = "0" * 64


def upgrade() -> None:
    op.add_column(
        "norms",
        sa.Column(
            "fragments_sha256",
            sa.String(length=64),
            nullable=False,
            server_default=_PLACEHOLDER,
        ),
    )
    op.alter_column("norms", "fragments_sha256", server_default=None)
    op.create_check_constraint(
        op.f("ck_norms_fragments_sha256_hex"),
        "norms",
        "fragments_sha256 ~ '^[0-9a-f]{64}$'",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_norms_fragments_sha256_hex"), "norms", type_="check")
    op.drop_column("norms", "fragments_sha256")
