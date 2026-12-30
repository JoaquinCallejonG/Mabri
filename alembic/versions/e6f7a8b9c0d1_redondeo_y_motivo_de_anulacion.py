"""redondeo del pago en efectivo y motivo de anulación

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-30 00:00:01.000000

Solo agrega columnas. Las ventas anteriores se cobraron sin redondeo: quedan en 0.
"""
from alembic import op
import sqlalchemy as sa


revision = "e6f7a8b9c0d1"
down_revision = "d5e6f7a8b9c0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ventas",
        sa.Column("redondeo", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("ventas", sa.Column("motivo_anulacion", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("ventas", "motivo_anulacion")
    op.drop_column("ventas", "redondeo")
