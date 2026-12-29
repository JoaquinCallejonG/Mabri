"""clientes, productos sin código, RUT único y fechas con zona horaria

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-12-29 00:00:02.000000

No borra datos. Si hay dos proveedores activos con el mismo RUT se detiene
antes de cambiar nada y dice cuáles son.
"""
from alembic import op
import sqlalchemy as sa


revision = "b3c4d5e6f7a8"
down_revision = "a2b3c4d5e6f7"
branch_labels = None
depends_on = None

# Las únicas fechas con hora que estaban sin zona en la base.
SIN_ZONA = (
    ("productos", "creado_en"),
    ("productos", "actualizado_en"),
    ("caja_movimientos", "created_at"),
)

RUT = "ltrim(translate(upper(rut), '.- ', ''), '0')"


def upgrade() -> None:
    repetidos = op.get_bind().execute(
        sa.text(
            f"""
            SELECT string_agg(nombre || ' (' || rut || ')', ' y ' ORDER BY id)
            FROM proveedores WHERE estado = 'activo'
            GROUP BY {RUT} HAVING count(*) > 1
            """
        )
    ).scalars().all()
    if repetidos:
        raise RuntimeError(
            "Hay proveedores activos con el mismo RUT. Vuelve a la versión anterior "
            "del código, desactiva los que sobran en la pantalla Proveedores y "
            f"repite la migración. Repetidos: {'; '.join(repetidos)}"
        )

    # M-22
    op.create_index(
        "uq_proveedores_rut_activo", "proveedores", [sa.text(RUT)],
        unique=True, postgresql_where=sa.text("estado = 'activo'"),
    )

    # M-04
    op.drop_constraint("productos_codigo_barras_key", "productos", type_="unique")
    op.alter_column("productos", "codigo_barras", nullable=True)
    op.execute("UPDATE productos SET codigo_barras = NULL WHERE trim(codigo_barras) = ''")
    op.create_index(
        "uq_productos_codigo_activo", "productos", ["codigo_barras"],
        unique=True, postgresql_where=sa.text("activo"),
    )

    # M-06
    for tabla, columna in SIN_ZONA:
        op.alter_column(
            tabla, columna,
            type_=sa.DateTime(timezone=True), existing_type=sa.DateTime(),
            existing_nullable=False, existing_server_default=sa.text("now()"),
        )

    # M-15
    op.create_table(
        "clientes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("rut", sa.String(length=20), nullable=True),
        sa.Column("telefono", sa.String(length=50), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("activo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True),
            server_default=sa.text("now()"), nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_clientes_rut_activo", "clientes", ["rut"],
        unique=True, postgresql_where=sa.text("activo"),
    )
    op.add_column("ventas", sa.Column("cliente_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_ventas_cliente", "ventas", "clientes", ["cliente_id"], ["id"]
    )
    op.create_index("ix_ventas_cliente_id", "ventas", ["cliente_id"])


def downgrade() -> None:
    op.drop_index("ix_ventas_cliente_id", table_name="ventas")
    op.drop_constraint("fk_ventas_cliente", "ventas", type_="foreignkey")
    op.drop_column("ventas", "cliente_id")
    op.drop_table("clientes")

    for tabla, columna in SIN_ZONA:
        op.alter_column(
            tabla, columna,
            type_=sa.DateTime(), existing_type=sa.DateTime(timezone=True),
            existing_nullable=False, existing_server_default=sa.text("now()"),
        )

    # La versión anterior exige un código, y que no se repita ni con inactivos.
    op.drop_index("uq_productos_codigo_activo", table_name="productos")
    op.execute(
        """
        UPDATE productos p SET codigo_barras = 'SIN-CODIGO-' || p.id
        WHERE codigo_barras IS NULL OR (NOT activo AND EXISTS (
            SELECT 1 FROM productos o
            WHERE o.codigo_barras = p.codigo_barras AND o.id <> p.id
        ))
        """
    )
    op.alter_column("productos", "codigo_barras", nullable=False)
    op.create_unique_constraint(
        "productos_codigo_barras_key", "productos", ["codigo_barras"]
    )
    op.drop_index("uq_proveedores_rut_activo", table_name="proveedores")
