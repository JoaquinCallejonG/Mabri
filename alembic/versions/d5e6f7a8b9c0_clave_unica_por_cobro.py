"""clave única por cobro: un cobro reintentado no se guarda dos veces

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-29 00:00:04.000000

Solo agrega una columna. Las ventas anteriores quedan sin clave.
"""
from alembic import op
import sqlalchemy as sa


revision = "d5e6f7a8b9c0"
down_revision = "c4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ventas", sa.Column("clave_cobro", sa.String(32), nullable=True))
    op.create_unique_constraint("uq_ventas_clave_cobro", "ventas", ["clave_cobro"])


def downgrade() -> None:
    op.drop_constraint("uq_ventas_clave_cobro", "ventas", type_="unique")
    op.drop_column("ventas", "clave_cobro")
