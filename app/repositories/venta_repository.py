from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.producto import Producto
from app.models.venta import Venta, VentaConsumo, VentaDetalle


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
        db.flush()

        return detalle

    @staticmethod
    def obtener_por_id(
        db: Session, venta_id: int, bloquear: bool = False
    ) -> Venta | None:
        return db.get(
            Venta,
            venta_id,
            with_for_update=bloquear or None,
            populate_existing=bloquear,
        )

    @staticmethod
    def obtener_por_boleta(db: Session, numero_boleta: int) -> Venta | None:
        return db.scalar(select(Venta).where(Venta.numero_boleta == numero_boleta))

    @staticmethod
    def listar_lineas(
        db: Session, venta_ids: list[int]
    ) -> list[tuple[VentaDetalle, str]]:
        """Líneas de varias ventas con el nombre de su producto."""
        sentencia = (
            select(VentaDetalle, Producto.nombre)
            .join(Producto, Producto.id == VentaDetalle.producto_id)
            .where(VentaDetalle.venta_id.in_(venta_ids))
            .order_by(VentaDetalle.id)
        )

        return [tuple(fila) for fila in db.execute(sentencia)]

    @staticmethod
    def listar_consumos(db: Session, venta_id: int) -> list[VentaConsumo]:
        sentencia = (
            select(VentaConsumo)
            .join(VentaDetalle, VentaDetalle.id == VentaConsumo.venta_detalle_id)
            .where(VentaDetalle.venta_id == venta_id)
        )

        return list(db.scalars(sentencia).all())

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

        sentencia = sentencia.order_by(Venta.fecha_venta.desc(), Venta.id.desc())

        return list(db.scalars(sentencia).all())
