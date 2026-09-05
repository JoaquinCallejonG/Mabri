from datetime import datetime

from sqlalchemy.orm import Session

from app.models.caja import CajaSesion
from app.repositories.caja_repository import CajaSesionRepository
from app.repositories.venta_repository import VentaRepository


class CajaService:
    @staticmethod
    def obtener_sesion_abierta(db: Session) -> CajaSesion | None:
        return CajaSesionRepository.obtener_abierta(db)

    @staticmethod
    def abrir_caja(
        db: Session,
        turno: str,
        monto_inicial: int,
        usuario_id: int,
    ) -> CajaSesion:
        if CajaSesionRepository.obtener_abierta(db) is not None:
            raise ValueError("Ya existe una caja abierta.")

        if not turno.strip():
            raise ValueError("Debes indicar el turno.")

        if monto_inicial < 0:
            raise ValueError("El monto inicial no puede ser negativo.")

        sesion = CajaSesion(
            usuario_apertura_id=usuario_id,
            turno=turno.strip(),
            monto_inicial=monto_inicial,
            estado="abierta",
        )

        return CajaSesionRepository.crear(db, sesion)

    @staticmethod
    def obtener_resumen_turno(db: Session, sesion: CajaSesion) -> dict:
        """
        Ahora filtra por `caja_sesion_id` directamente (decisión
        confirmada, sección 5.1 de la revisión original) en vez de
        aproximar por fecha de apertura.
        """

        ventas = VentaRepository.listar_por_sesion(db, sesion.id)

        resumen = {
            "cantidad_ventas": len(ventas),
            "total_ventas": 0,
            "total_efectivo": 0,
            "total_debito": 0,
            "total_credito": 0,
            "total_transferencia": 0,
        }

        for venta in ventas:
            resumen["total_ventas"] += venta.total
            clave = f"total_{venta.metodo_pago}"

            if clave in resumen:
                resumen[clave] += venta.total

        return resumen

    @staticmethod
    def cerrar_caja(
        db: Session,
        efectivo_contado: int,
        usuario_id: int,
        observacion: str | None = None,
    ) -> tuple[CajaSesion, int]:
        sesion = CajaSesionRepository.obtener_abierta(db)

        if sesion is None:
            raise ValueError("No hay una caja abierta para cerrar.")

        if efectivo_contado < 0:
            raise ValueError("El efectivo contado no puede ser negativo.")

        resumen = CajaService.obtener_resumen_turno(db, sesion)
        monto_esperado = sesion.monto_inicial + resumen["total_efectivo"]
        diferencia = efectivo_contado - monto_esperado

        sesion.efectivo_contado = efectivo_contado
        sesion.monto_esperado = monto_esperado
        sesion.diferencia = diferencia
        sesion.observacion = observacion
        sesion.estado = "cerrada"
        sesion.usuario_cierre_id = usuario_id
        sesion.fecha_cierre = datetime.now()

        CajaSesionRepository.guardar(db, sesion)

        return sesion, diferencia
