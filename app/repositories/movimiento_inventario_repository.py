from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventario import MovimientoInventario


class MovimientoInventarioRepository:
    """
    Acceso a datos de movimientos de inventario.

    No decide reglas de negocio (eso vive en InventarioService):
    solo consulta y guarda.
    """

    @staticmethod
    def crear(
        db: Session,
        movimiento: MovimientoInventario,
    ) -> MovimientoInventario:
        db.add(movimiento)
        db.flush()
        db.refresh(movimiento)

        return movimiento

    @staticmethod
    def listar_ultimos(
        db: Session,
        limite: int = 20,
    ) -> list[MovimientoInventario]:
        sentencia = (
            select(MovimientoInventario)
            .order_by(MovimientoInventario.fecha_movimiento.desc())
            .limit(limite)
        )

        return list(db.scalars(sentencia).all())

    @staticmethod
    def listar_por_producto(
        db: Session,
        producto_id: int,
        limite: int = 50,
    ) -> list[MovimientoInventario]:
        sentencia = (
            select(MovimientoInventario)
            .where(MovimientoInventario.producto_id == producto_id)
            .order_by(MovimientoInventario.fecha_movimiento.desc())
            .limit(limite)
        )

        return list(db.scalars(sentencia).all())
