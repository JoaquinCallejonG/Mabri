"""corrección de facturas, bodegas y movimientos de bodega

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-12-29 00:00:03.000000

`bodegas` y `movimientos_bodega` pueden existir ya, creadas a mano. Si existen
se conservan con sus datos y solo se completa lo que falte; si no, se crean.
"""
from alembic import op
import sqlalchemy as sa


revision = "c4d5e6f7a8b9"
down_revision = "b3c4d5e6f7a8"
branch_labels = None
depends_on = None


def _creado() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True),
        server_default=sa.text("now()"), nullable=False,
    )


def _completar(tabla: str) -> None:
    """Deja una tabla que ya existía igual a la que se habría creado."""
    base = sa.inspect(op.get_bind())
    creado = next(c for c in base.get_columns(tabla) if c["name"] == "created_at")
    if not creado["type"].timezone:
        op.alter_column(
            tabla, "created_at",
            type_=sa.DateTime(timezone=True), existing_type=sa.DateTime(),
            existing_nullable=False, existing_server_default=sa.text("now()"),
        )


def _enlazar(columna: str, destino: str) -> None:
    base = sa.inspect(op.get_bind())
    enlaces = [f["constrained_columns"] for f in base.get_foreign_keys("movimientos_bodega")]
    if [columna] not in enlaces:
        op.create_foreign_key(
            f"fk_movimientos_bodega_{columna}", "movimientos_bodega", destino,
            [columna], ["id"],
        )
    indice = f"ix_movimientos_bodega_{columna}"
    if indice not in [i["name"] for i in base.get_indexes("movimientos_bodega")]:
        op.create_index(indice, "movimientos_bodega", [columna])


def upgrade() -> None:
    op.add_column(
        "facturas_compra",
        sa.Column("ajuste", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "factura_cambios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "factura_id", sa.Integer(), sa.ForeignKey("facturas_compra.id"), nullable=False
        ),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=False),
        _creado(),
    )
    op.create_index("ix_factura_cambios_factura_id", "factura_cambios", ["factura_id"])

    tablas = sa.inspect(op.get_bind()).get_table_names()
    if "bodegas" in tablas:
        _completar("bodegas")
    else:
        op.create_table(
            "bodegas",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("nombre", sa.String(150), nullable=False),
            sa.Column("ubicacion", sa.String(250), nullable=True),
            sa.Column("descripcion", sa.Text(), nullable=True),
            sa.Column("estado", sa.String(30), server_default="activo", nullable=False),
            _creado(),
        )

    if "movimientos_bodega" in tablas:
        _completar("movimientos_bodega")
        huerfanos = op.get_bind().scalar(
            sa.text(
                """
                SELECT count(*) FROM movimientos_bodega m
                WHERE NOT EXISTS (SELECT 1 FROM productos p WHERE p.id = m.producto_id)
                   OR NOT EXISTS (SELECT 1 FROM bodegas b WHERE b.id = m.bodega_id)
                """
            )
        )
        if huerfanos:
            raise RuntimeError(
                f"Hay {huerfanos} movimientos de bodega de un producto o una bodega que "
                "no existe. No se cambió nada: avísale a Claude para revisarlos."
            )
    else:
        op.create_table(
            "movimientos_bodega",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("producto_id", sa.Integer(), nullable=False),
            sa.Column("bodega_id", sa.Integer(), nullable=False),
            sa.Column("tipo_movimiento", sa.String(30), nullable=False),
            sa.Column("cantidad", sa.Integer(), nullable=False),
            sa.Column("origen", sa.String(50), nullable=True),
            sa.Column("referencia_id", sa.Integer(), nullable=True),
            sa.Column("descripcion", sa.Text(), nullable=True),
            _creado(),
        )
    _enlazar("producto_id", "productos")
    _enlazar("bodega_id", "bodegas")


def downgrade() -> None:
    # Las bodegas pueden ser anteriores a esta migración: no se borran.
    op.drop_table("factura_cambios")
    op.drop_column("facturas_compra", "ajuste")
