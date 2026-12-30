from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.caja import CajaMovimiento, CajaSesion
from app.models.usuario import Usuario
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
    def listar_cerradas(
        db: Session, limite: int, antes_de: int | None = None
    ) -> list[CajaSesion]:
        """Del cierre más nuevo al más antiguo. `antes_de` es un id de turno."""
        sentencia = select(CajaSesion).where(CajaSesion.estado == "cerrada")
        if antes_de is not None:
            sentencia = sentencia.where(CajaSesion.id < antes_de)

        return list(
            db.scalars(sentencia.order_by(CajaSesion.id.desc()).limit(limite)).all()
        )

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
        turno = CajaMovimientoRepository.resumir_turnos(db, [caja_sesion_id])
        return {
            tipo: monto
            for (_, tipo), (_, monto) in turno.items()
            if tipo in ("INGRESO", "RETIRO")
        }

    @staticmethod
    def resumir_turnos(
        db: Session, sesion_ids: list[int]
    ) -> dict[tuple[int, str], tuple[int, int]]:
        """{(turno, tipo de movimiento): (cantidad, monto con su signo)}."""
        sentencia = (
            select(
                CajaMovimiento.caja_sesion_id,
                CajaMovimiento.tipo_movimiento,
                func.count(CajaMovimiento.id),
                func.sum(CajaMovimiento.monto),
            )
            .where(CajaMovimiento.caja_sesion_id.in_(sesion_ids))
            .group_by(CajaMovimiento.caja_sesion_id, CajaMovimiento.tipo_movimiento)
        )

        return {
            (sesion_id, tipo): (cantidad, int(monto))
            for sesion_id, tipo, cantidad, monto in db.execute(sentencia)
        }

    @staticmethod
    def listar_anulaciones(
        db: Session, caja_sesion_id: int
    ) -> list[tuple[CajaMovimiento, Venta, str | None]]:
        """[(movimiento, venta, quién la anuló)] hechas en este turno."""
        sentencia = (
            select(CajaMovimiento, Venta, Usuario.nombre)
            .join(Venta, Venta.id == CajaMovimiento.referencia_id)
            .outerjoin(Usuario, Usuario.id == CajaMovimiento.usuario_id)
            .where(
                CajaMovimiento.caja_sesion_id == caja_sesion_id,
                CajaMovimiento.tipo_movimiento == "ANULACION_VENTA",
            )
            .order_by(CajaMovimiento.id.desc())
        )

        return [tuple(fila) for fila in db.execute(sentencia)]

    @staticmethod
    def sumar_anuladas_despues(db: Session, caja_sesion_id: int) -> dict[str, int]:
        """
        {medio de pago: total} de las ventas de este turno que se anularon en
        otro posterior: contaban al cerrar, aunque ahora ya no sumen.
        """
        sentencia = (
            select(Venta.metodo_pago, func.sum(Venta.total))
            .join(CajaMovimiento, CajaMovimiento.referencia_id == Venta.id)
            .where(
                Venta.caja_sesion_id == caja_sesion_id,
                CajaMovimiento.tipo_movimiento == "ANULACION_VENTA",
                CajaMovimiento.caja_sesion_id.is_distinct_from(caja_sesion_id),
            )
            .group_by(Venta.metodo_pago)
        )

        return {medio: int(total) for medio, total in db.execute(sentencia)}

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
