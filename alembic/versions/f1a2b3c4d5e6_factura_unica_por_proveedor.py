"""impedir la misma factura vigente dos veces por proveedor

Revision ID: f1a2b3c4d5e6
Revises: e0f1a2b3c4d5
Create Date: 2026-12-29 00:00:00.000000

No modifica ni borra facturas. Si ya hay duplicadas, se detiene antes de
cambiar nada y dice cuáles son: hay que anular la que sobra y repetir.
"""
from alembic import op
import sqlalchemy as sa


revision = "f1a2b3c4d5e6"
down_revision = "e0f1a2b3c4d5"
branch_labels = None
depends_on = None

INDICE = "uq_facturas_compra_proveedor_numero_vigente"
NUMERO = "ltrim(translate(numero_factura, '. ', ''), '0')"


def upgrade() -> None:
    duplicadas = op.get_bind().execute(
        sa.text(
            f"""
            SELECT p.nombre, {NUMERO} AS numero, count(*) AS veces
            FROM facturas_compra f JOIN proveedores p ON p.id = f.proveedor_id
            WHERE f.estado <> 'anulada'
            GROUP BY f.proveedor_id, p.nombre, {NUMERO}
            HAVING count(*) > 1
            """
        )
    ).all()
    if duplicadas:
        lista = "; ".join(f"{d.nombre} Nº{d.numero} ({d.veces} veces)" for d in duplicadas)
        raise RuntimeError(
            "Hay facturas repetidas. Anula en la pantalla Facturas las que "
            "sobran y vuelve a correr la migración. Si no deja anular porque "
            "parte ya se vendió, corrige antes el stock con un ajuste en "
            f"Inventario. Repetidas: {lista}"
        )

    op.create_index(
        INDICE,
        "facturas_compra",
        ["proveedor_id", sa.text(NUMERO)],
        unique=True,
        postgresql_where=sa.text("estado <> 'anulada'"),
    )


def downgrade() -> None:
    op.drop_index(INDICE, table_name="facturas_compra")
