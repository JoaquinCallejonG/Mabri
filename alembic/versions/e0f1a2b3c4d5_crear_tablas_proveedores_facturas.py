"""crear tablas proveedores, facturas_compra y factura_detalles

Revision ID: e0f1a2b3c4d5
Revises: b7c8d9e0f1a2
Create Date: 2026-09-06 00:00:00.000000

Corrección respecto a la versión anterior de esta migración: se
asumía que `proveedores` y `facturas_compra` ya existían físicamente
en la base (según un volcado que resultó no reflejar esta base real).
Al verificar con sqlalchemy.inspect() se confirmó que ninguna de las
tres tablas existe todavía, así que esta migración las crea las tres
desde cero, en orden de dependencia.
"""
from alembic import op
import sqlalchemy as sa


revision = "e0f1a2b3c4d5"
down_revision = "b7c8d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proveedores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo_interno", sa.String(length=10), nullable=True),
        sa.Column("rut", sa.String(length=20), nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("direccion", sa.String(length=250), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("telefono", sa.String(length=50), nullable=True),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=30), nullable=False, server_default="activo"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "facturas_compra",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("proveedor_id", sa.Integer(), nullable=False),
        sa.Column("numero_factura", sa.String(length=50), nullable=False),
        sa.Column("rut_empresa", sa.String(length=20), nullable=False),
        sa.Column("fecha_emision", sa.Date(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column("monto_neto", sa.Integer(), nullable=False),
        sa.Column("iva", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("monto_total", sa.Integer(), nullable=False),
        sa.Column("item_factura", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=30), nullable=False, server_default="pendiente"),
        sa.Column("archivo_path", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["proveedor_id"], ["proveedores.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_facturas_compra_proveedor_id"),
        "facturas_compra",
        ["proveedor_id"],
        unique=False,
    )

    op.create_table(
        "factura_detalles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("factura_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Integer(), nullable=False),
        sa.Column("costo_unitario", sa.Integer(), nullable=False),
        sa.Column("subtotal", sa.Integer(), nullable=False),
        sa.Column("cantidad_disponible", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["factura_id"], ["facturas_compra.id"]),
        sa.ForeignKeyConstraint(["producto_id"], ["productos.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_factura_detalles_factura_id"),
        "factura_detalles",
        ["factura_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_factura_detalles_producto_id"),
        "factura_detalles",
        ["producto_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_factura_detalles_producto_id"), table_name="factura_detalles")
    op.drop_index(op.f("ix_factura_detalles_factura_id"), table_name="factura_detalles")
    op.drop_table("factura_detalles")
    op.drop_index(op.f("ix_facturas_compra_proveedor_id"), table_name="facturas_compra")
    op.drop_table("facturas_compra")
    op.drop_table("proveedores")
