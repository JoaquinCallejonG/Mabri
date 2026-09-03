"""crear tabla movimientos_inventario

Revision ID: a1b2c3d4e5f6
Revises: 710475989946
Create Date: 2026-09-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '710475989946'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'movimientos_inventario',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('producto_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('cantidad', sa.Integer(), nullable=False),
        sa.Column('stock_anterior', sa.Integer(), nullable=False),
        sa.Column('stock_nuevo', sa.Integer(), nullable=False),
        sa.Column('motivo', sa.String(length=150), nullable=True),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column(
            'fecha_movimiento',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['producto_id'], ['productos.id']),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_movimientos_inventario_producto_id'),
        'movimientos_inventario',
        ['producto_id'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f('ix_movimientos_inventario_producto_id'),
        table_name='movimientos_inventario',
    )
    op.drop_table('movimientos_inventario')
