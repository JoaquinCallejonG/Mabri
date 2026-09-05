"""ampliar venta y caja: vinculo a sesion, numero de boleta, diferencia de cierre

Revision ID: b7c8d9e0f1a2
Revises: c9d0e1f2a3b4
Create Date: 2026-09-04 00:00:01.000000

Aplica las 4 decisiones confirmadas de la revisión de Caja:
1. Vincular `ventas` y `caja_movimientos` a su `caja_sesiones` (en vez
   de la aproximación por fecha).
2. Número de boleta correlativo por venta, con secuencia propia.
3. Guardar `monto_esperado` y `diferencia` como columnas de
   `caja_sesiones` (antes solo se calculaban al cerrar, sin persistir).
4. (El % de IVA es solo un valor de JavaScript, no requiere columna.)

Requiere haber aplicado antes `c9d0e1f2a3b4` (o su `alembic stamp`
equivalente si esas tablas ya existían).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c8d9e0f1a2'
down_revision: Union[str, Sequence[str], None] = 'c9d0e1f2a3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Vincular ventas y caja_movimientos a su sesión de caja
    op.add_column(
        'ventas',
        sa.Column('caja_sesion_id', sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        'fk_ventas_caja_sesion',
        'ventas', 'caja_sesiones',
        ['caja_sesion_id'], ['id'],
    )
    op.create_index(
        op.f('ix_ventas_caja_sesion_id'),
        'ventas', ['caja_sesion_id'], unique=False,
    )

    op.add_column(
        'caja_movimientos',
        sa.Column('caja_sesion_id', sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        'fk_caja_movimientos_caja_sesion',
        'caja_movimientos', 'caja_sesiones',
        ['caja_sesion_id'], ['id'],
    )
    op.create_index(
        op.f('ix_caja_movimientos_caja_sesion_id'),
        'caja_movimientos', ['caja_sesion_id'], unique=False,
    )

    # 2. Número de boleta correlativo — secuencia propia, independiente
    #    del id interno, para poder administrarla por separado a futuro.
    op.execute("CREATE SEQUENCE IF NOT EXISTS boleta_numero_seq START 1")

    op.add_column(
        'ventas',
        sa.Column('numero_boleta', sa.Integer(), nullable=True),
    )

    # Backfill de las ventas que ya existieran antes de este cambio
    # (si las hay), en orden cronológico, para no dejar huecos.
    op.execute(
        """
        UPDATE ventas
        SET numero_boleta = sub.nuevo_numero
        FROM (
            SELECT id, nextval('boleta_numero_seq') AS nuevo_numero
            FROM ventas
            ORDER BY fecha_venta ASC
        ) AS sub
        WHERE ventas.id = sub.id AND ventas.numero_boleta IS NULL
        """
    )

    op.execute(
        "ALTER TABLE ventas ALTER COLUMN numero_boleta "
        "SET DEFAULT nextval('boleta_numero_seq')"
    )
    op.alter_column('ventas', 'numero_boleta', nullable=False)
    op.create_unique_constraint(
        'uq_ventas_numero_boleta', 'ventas', ['numero_boleta']
    )
    op.execute(
        "ALTER SEQUENCE boleta_numero_seq OWNED BY ventas.numero_boleta"
    )

    # 3. Diferencia de cierre como columna persistida
    op.add_column(
        'caja_sesiones',
        sa.Column('monto_esperado', sa.Integer(), nullable=True),
    )
    op.add_column(
        'caja_sesiones',
        sa.Column('diferencia', sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('caja_sesiones', 'diferencia')
    op.drop_column('caja_sesiones', 'monto_esperado')

    op.drop_constraint('uq_ventas_numero_boleta', 'ventas', type_='unique')
    op.drop_column('ventas', 'numero_boleta')
    op.execute("DROP SEQUENCE IF EXISTS boleta_numero_seq")

    op.drop_index(
        op.f('ix_caja_movimientos_caja_sesion_id'),
        table_name='caja_movimientos',
    )
    op.drop_constraint(
        'fk_caja_movimientos_caja_sesion', 'caja_movimientos', type_='foreignkey'
    )
    op.drop_column('caja_movimientos', 'caja_sesion_id')

    op.drop_index(op.f('ix_ventas_caja_sesion_id'), table_name='ventas')
    op.drop_constraint('fk_ventas_caja_sesion', 'ventas', type_='foreignkey')
    op.drop_column('ventas', 'caja_sesion_id')
