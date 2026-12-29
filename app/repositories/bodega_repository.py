from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.bodega import Bodega, MovimientoBodega


class BodegaRepository:
    """Consultas de bodegas. Las reglas están en BodegaService."""

    @staticmethod
    def listar(db: Session) -> list[Bodega]:
        return list(db.scalars(select(Bodega).order_by(Bodega.nombre, Bodega.id)))

    @staticmethod
    def bloquear(db: Session, bodega_ids) -> dict[int, Bodega]:
        """Reserva las bodegas hasta el commit, siempre en orden de id."""
        sentencia = (
            select(Bodega)
            .where(Bodega.id.in_(set(bodega_ids)))
            .order_by(Bodega.id)
            .with_for_update(key_share=True)  # no choca con quien solo la menciona
            .execution_options(populate_existing=True)
        )
        return {bodega.id: bodega for bodega in db.scalars(sentencia)}

    @staticmethod
    def existencias(
        db: Session, producto_id: int | None = None, bodega_id: int | None = None
    ) -> dict[tuple[int, int], int]:
        """{(bodega_id, producto_id): unidades}. Única suma de lo que hay en bodega."""
        db.flush()
        tipo = func.lower(MovimientoBodega.tipo_movimiento)
        total = func.sum(
            case(
                (tipo == "entrada", MovimientoBodega.cantidad),
                (tipo == "salida", -MovimientoBodega.cantidad),
                else_=0,
            )
        )
        sentencia = (
            select(MovimientoBodega.bodega_id, MovimientoBodega.producto_id, total)
            .group_by(MovimientoBodega.bodega_id, MovimientoBodega.producto_id)
            .having(total != 0)
        )
        if producto_id is not None:
            sentencia = sentencia.where(MovimientoBodega.producto_id == producto_id)
        if bodega_id is not None:
            sentencia = sentencia.where(MovimientoBodega.bodega_id == bodega_id)
        return {(b, p): int(unidades) for b, p, unidades in db.execute(sentencia)}

    @staticmethod
    def bodega_de_factura(db: Session, factura_id: int) -> int | None:
        return db.scalar(
            select(MovimientoBodega.bodega_id)
            .where(
                MovimientoBodega.origen == "factura",
                MovimientoBodega.referencia_id == factura_id,
            )
            .order_by(MovimientoBodega.id)
            .limit(1)
        )

    @staticmethod
    def crear_movimiento(db: Session, movimiento: MovimientoBodega) -> MovimientoBodega:
        db.add(movimiento)
        db.flush()
        return movimiento

    @staticmethod
    def listar_movimientos(db: Session, limite: int = 50) -> list[MovimientoBodega]:
        sentencia = (
            select(MovimientoBodega).order_by(MovimientoBodega.id.desc()).limit(limite)
        )
        return list(db.scalars(sentencia))
