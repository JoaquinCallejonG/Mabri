"""una sola caja abierta, quién registra cada retiro y costo de cada venta

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-12-29 00:00:01.000000

Solo agrega: no modifica ni borra ventas, cajas ni facturas. Las ventas
anteriores quedan con costo vacío, porque ese dato no se guardaba.
Si hay más de una caja abierta se detiene antes de cambiar nada.
"""
from alembic import op
import sqlalchemy as sa


revision = "a2b3c4d5e6f7"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    abiertas = op.get_bind().execute(
        sa.text("SELECT id FROM caja_sesiones WHERE estado = 'abierta' ORDER BY id")
    ).scalars().all()
    if len(abiertas) > 1:
        raise RuntimeError(
            f"Hay {len(abiertas)} cajas abiertas a la vez (números {abiertas}). "
            "Vuelve a la versión anterior del código, cierra las que sobran desde "
            "la pantalla Caja hasta que quede una, y repite la migración."
        )

    # M-05: la base impide dos cajas abiertas.
    op.create_index(
        "uq_caja_sesiones_una_abierta",
        "caja_sesiones",
        ["estado"],
        unique=True,
        postgresql_where=sa.text("estado = 'abierta'"),
    )

    # M-10: quién registró el ingreso o retiro.
    op.add_column("caja_movimientos", sa.Column("usuario_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_caja_movimientos_usuario",
        "caja_movimientos", "usuarios", ["usuario_id"], ["id"],
    )

    # M-14: cuánto costó cada línea y de qué lotes salió.
    op.add_column("venta_detalles", sa.Column("costo_total", sa.Integer(), nullable=True))
    op.create_table(
        "venta_consumos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("venta_detalle_id", sa.Integer(), nullable=False),
        sa.Column("factura_detalle_id", sa.Integer(), nullable=True),
        sa.Column("cantidad", sa.Integer(), nullable=False),
        sa.Column("costo_unitario", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["venta_detalle_id"], ["venta_detalles.id"]),
        sa.ForeignKeyConstraint(["factura_detalle_id"], ["factura_detalles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_venta_consumos_venta_detalle_id", "venta_consumos", ["venta_detalle_id"]
    )
    op.create_index(
        "ix_venta_consumos_factura_detalle_id", "venta_consumos", ["factura_detalle_id"]
    )


def downgrade() -> None:
    op.drop_table("venta_consumos")
    op.drop_column("venta_detalles", "costo_total")
    op.drop_constraint(
        "fk_caja_movimientos_usuario", "caja_movimientos", type_="foreignkey"
    )
    op.drop_column("caja_movimientos", "usuario_id")
    op.drop_index("uq_caja_sesiones_una_abierta", table_name="caja_sesiones")
