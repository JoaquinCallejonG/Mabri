from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.venta import Venta, VentaDetalle


class VentaRepository:
    """
    Acceso a datos de ventas. No decide reglas de negocio: eso vive
    en VentaService.
    """

    @staticmethod
    def crear_encabezado(db: Session, venta: Venta) -> Venta:
        db.add(venta)
        db.flush()  # asigna venta.id sin cerrar la transacción

        return venta

    @staticmethod
    def agregar_detalle(db: Session, detalle: VentaDetalle) -> VentaDetalle:
        db.add(detalle)

        return detalle

    @staticmethod
    def obtener_por_id(db: Session, venta_id: int) -> Venta | None:
        return db.get(Venta, venta_id)

    @staticmethod
    def listar_detalles(db: Session, venta_id: int) -> list[VentaDetalle]:
        sentencia = select(VentaDetalle).where(
            VentaDetalle.venta_id == venta_id
        )

        return list(db.scalars(sentencia).all())

    @staticmethod
    def listar_por_sesion(
        db: Session,
        caja_sesion_id: int,
        incluir_anuladas: bool = False,
    ) -> list[Venta]:
        """
        Reemplaza la aproximación anterior por fecha: ahora que
        `ventas.caja_sesion_id` existe, se filtra directamente por la
        sesión de caja (decisión confirmada, sección 5.1).
        """

        sentencia = select(Venta).where(Venta.caja_sesion_id == caja_sesion_id)

        if not incluir_anuladas:
            sentencia = sentencia.where(Venta.estado == "completada")

        sentencia = sentencia.order_by(Venta.fecha_venta.desc())

        return list(db.scalars(sentencia).all())
