from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.caja import CajaMovimiento, CajaSesion
from app.models.venta import Venta


class CajaSesionRepository:
    @staticmethod
    def obtener_abierta(db: Session, bloquear: bool = False) -> CajaSesion | None:
        """
        Con `bloquear`, las operaciones de caja pasan de a una: nadie vende
        ni retira mientras otra persona está cerrando el turno.
        """
        sentencia = select(CajaSesion).where(CajaSesion.estado == "abierta")

        if bloquear:
            sentencia = sentencia.with_for_update().execution_options(
                populate_existing=True
            )

        return db.scalar(sentencia)

    @staticmethod
    def obtener_por_id(db: Session, sesion_id: int) -> CajaSesion | None:
        return db.get(CajaSesion, sesion_id)

    @staticmethod
    def crear(db: Session, sesion: CajaSesion) -> CajaSesion:
        db.add(sesion)
        db.commit()
        db.refresh(sesion)

        return sesion

    @staticmethod
    def guardar(db: Session, sesion: CajaSesion) -> CajaSesion:
        db.commit()
        db.refresh(sesion)

        return sesion


class CajaMovimientoRepository:
    @staticmethod
    def crear(db: Session, movimiento: CajaMovimiento) -> CajaMovimiento:
        db.add(movimiento)
        db.flush()

        return movimiento

    @staticmethod
    def listar_manuales(db: Session, caja_sesion_id: int) -> list[CajaMovimiento]:
        """Ingresos y retiros del turno, del más nuevo al más antiguo."""
        sentencia = (
            select(CajaMovimiento)
            .where(
                CajaMovimiento.caja_sesion_id == caja_sesion_id,
                CajaMovimiento.tipo_movimiento.in_(("INGRESO", "RETIRO")),
            )
            .order_by(CajaMovimiento.id.desc())
        )

        return list(db.scalars(sentencia).all())

    @staticmethod
    def sumar_manuales(db: Session, caja_sesion_id: int) -> dict[str, int]:
        sentencia = (
            select(CajaMovimiento.tipo_movimiento, func.sum(CajaMovimiento.monto))
            .where(
                CajaMovimiento.caja_sesion_id == caja_sesion_id,
                CajaMovimiento.tipo_movimiento.in_(("INGRESO", "RETIRO")),
            )
            .group_by(CajaMovimiento.tipo_movimiento)
        )

        return {tipo: int(total) for tipo, total in db.execute(sentencia)}

    @staticmethod
    def sumar_devoluciones_de_otros_turnos(db: Session, caja_sesion_id: int) -> int:
        """
        Efectivo devuelto en este turno por ventas de turnos anteriores
        (negativo). Las del mismo turno ya no cuentan como venta.
        """
        sentencia = (
            select(func.coalesce(func.sum(CajaMovimiento.monto), 0))
            .join(Venta, Venta.id == CajaMovimiento.referencia_id)
            .where(
                CajaMovimiento.caja_sesion_id == caja_sesion_id,
                CajaMovimiento.tipo_movimiento == "ANULACION_VENTA",
                Venta.metodo_pago == "efectivo",
                Venta.caja_sesion_id.is_distinct_from(caja_sesion_id),
            )
        )

        return int(db.scalar(sentencia))
