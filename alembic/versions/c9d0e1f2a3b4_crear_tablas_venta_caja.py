"""crear tablas venta, venta_detalle, caja_sesion y caja_movimiento

Revision ID: c9d0e1f2a3b4
Revises: a1b2c3d4e5f6
Create Date: 2026-09-04 00:00:00.000000

IMPORTANTE — lee esto antes de aplicar:
Tu base real (parametros.md) ya tiene creadas físicamente estas cuatro
tablas (probablemente a mano, sin pasar por Alembic), igual que pasó
con `movimientos_inventario`. Antes de aplicar esta migración,
verifica en tu base real:

    \\d ventas
    \\d venta_detalles
    \\d caja_sesiones
    \\d caja_movimientos

- Si las cuatro tablas YA EXISTEN con esa estructura: NO corras
  `alembic upgrade head`. Corre en su lugar:

      alembic stamp c9d0e1f2a3b4

  para que Alembic la marque como "ya aplicada" sin repetir el
  CREATE TABLE (que fallaría con "relation already exists").

- Si NO existen todavía: `alembic upgrade head` funciona normal.

`down_revision` apunta a `a1b2c3d4e5f6` (la migración de
`movimientos_inventario` de la revisión de Inventario). Si tu
historial real de Alembic tiene otro id como cabeza, ajústalo aquí
y ejecuta `alembic heads` para confirmar cuál es.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c9d0e1f2a3b4'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ventas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('subtotal', sa.Integer(), nullable=False),
        sa.Column('descuento', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total', sa.Integer(), nullable=False),
        sa.Column('metodo_pago', sa.String(length=30), nullable=False),
        sa.Column('monto_recibido', sa.Integer(), nullable=True),
        sa.Column(
            'estado',
            sa.String(length=20),
            nullable=False,
            server_default='completada',
        ),
        sa.Column(
            'fecha_venta',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'venta_detalles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('venta_id', sa.Integer(), nullable=False),
        sa.Column('producto_id', sa.Integer(), nullable=False),
        sa.Column('cantidad', sa.Integer(), nullable=False),
        sa.Column('precio_unitario', sa.Integer(), nullable=False),
        sa.Column('subtotal', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['venta_id'], ['ventas.id']),
        sa.ForeignKeyConstraint(['producto_id'], ['productos.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_venta_detalles_venta_id'),
        'venta_detalles', ['venta_id'], unique=False,
    )
    op.create_index(
        op.f('ix_venta_detalles_producto_id'),
        'venta_detalles', ['producto_id'], unique=False,
    )

    op.create_table(
        'caja_sesiones',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_apertura_id', sa.Integer(), nullable=False),
        sa.Column('usuario_cierre_id', sa.Integer(), nullable=True),
        sa.Column('turno', sa.String(length=30), nullable=False),
        sa.Column('monto_inicial', sa.Integer(), nullable=False),
        sa.Column('efectivo_contado', sa.Integer(), nullable=True),
        sa.Column('observacion', sa.String(length=255), nullable=True),
        sa.Column(
            'estado',
            sa.String(length=20),
            nullable=False,
            server_default='abierta',
        ),
        sa.Column(
            'fecha_apertura',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('fecha_cierre', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['usuario_apertura_id'], ['usuarios.id']),
        sa.ForeignKeyConstraint(['usuario_cierre_id'], ['usuarios.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'caja_movimientos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tipo_movimiento', sa.String(length=30), nullable=False),
        sa.Column('origen', sa.String(length=50), nullable=True),
        sa.Column('referencia_id', sa.Integer(), nullable=True),
        sa.Column('monto', sa.Integer(), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('descripcion', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('caja_movimientos')
    op.drop_table('caja_sesiones')
    op.drop_index(op.f('ix_venta_detalles_producto_id'), table_name='venta_detalles')
    op.drop_index(op.f('ix_venta_detalles_venta_id'), table_name='venta_detalles')
    op.drop_table('venta_detalles')
    op.drop_table('ventas')
