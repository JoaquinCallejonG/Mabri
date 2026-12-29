from datetime import datetime

from sqlalchemy import func, select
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
    def obtener_por_clave(db: Session, clave_cobro: str) -> Venta | None:
        return db.scalar(select(Venta).where(Venta.clave_cobro == clave_cobro))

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

    @staticmethod
    def listar_por_cliente(db: Session, cliente_id: int) -> list[Venta]:
        sentencia = (
            select(Venta)
            .where(Venta.cliente_id == cliente_id)
            .order_by(Venta.fecha_venta.desc(), Venta.id.desc())
        )

        return list(db.scalars(sentencia).all())

    @staticmethod
    def listar_ultimas(
        db: Session, desde: datetime, hasta: datetime, limite: int
    ) -> list[Venta]:
        sentencia = (
            select(Venta)
            .where(Venta.fecha_venta >= desde, Venta.fecha_venta < hasta)
            .order_by(Venta.fecha_venta.desc(), Venta.id.desc())
            .limit(limite)
        )

        return list(db.scalars(sentencia).all())

    @staticmethod
    def sumar_por_medio_de_pago(
        db: Session, desde: datetime, hasta: datetime
    ) -> dict[str, tuple[int, int]]:
        """{medio: (cantidad de ventas, total)}, sin anuladas."""
        sentencia = (
            select(Venta.metodo_pago, func.count(Venta.id), func.sum(Venta.total))
            .where(
                Venta.estado == "completada",
                Venta.fecha_venta >= desde,
                Venta.fecha_venta < hasta,
            )
            .group_by(Venta.metodo_pago)
        )

        return {
            medio: (cantidad, int(total))
            for medio, cantidad, total in db.execute(sentencia)
        }

    @staticmethod
    def contar_unidades(db: Session, desde: datetime, hasta: datetime) -> int:
        """Unidades vendidas en el período, sin anuladas."""
        sentencia = (
            select(func.coalesce(func.sum(VentaDetalle.cantidad), 0))
            .join(Venta, Venta.id == VentaDetalle.venta_id)
            .where(
                Venta.estado == "completada",
                Venta.fecha_venta >= desde,
                Venta.fecha_venta < hasta,
            )
        )

        return int(db.scalar(sentencia))

    @staticmethod
    def resumir_por_cliente(db: Session) -> dict[int, dict]:
        """Compras de cada cliente, sin anuladas."""
        sentencia = (
            select(
                Venta.cliente_id,
                func.count(Venta.id),
                func.sum(Venta.total),
                func.max(Venta.fecha_venta),
            )
            .where(Venta.cliente_id.is_not(None), Venta.estado == "completada")
            .group_by(Venta.cliente_id)
        )

        return {
            cliente_id: {"compras": cantidad, "total": int(total), "ultima": ultima}
            for cliente_id, cantidad, total, ultima in db.execute(sentencia)
        }
