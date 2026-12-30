from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.factura import FacturaCambio, FacturaCompra, FacturaDetalle
from app.models.usuario import Usuario
from app.models.venta import Venta, VentaConsumo, VentaDetalle


class FacturaRepository:
    """
    Acceso a datos de facturas de compra. No decide reglas de
    negocio (eso vive en FacturaService): solo consulta y guarda.
    """

    @staticmethod
    def crear_encabezado(db: Session, factura: FacturaCompra) -> FacturaCompra:
        db.add(factura)
        db.flush()  # asigna factura.id sin cerrar la transacción
        return factura

    @staticmethod
    def agregar_detalle(db: Session, detalle: FacturaDetalle) -> FacturaDetalle:
        db.add(detalle)
        db.flush()
        return detalle

    @staticmethod
    def listar_todas(db: Session, limite: int = 200) -> list[FacturaCompra]:
        sentencia = (
            select(FacturaCompra)
            .order_by(FacturaCompra.created_at.desc())
            .limit(limite)
        )
        return list(db.scalars(sentencia).all())

    @staticmethod
    def obtener_por_id(
        db: Session, factura_id: int, bloquear: bool = False
    ) -> FacturaCompra | None:
        return db.get(
            FacturaCompra,
            factura_id,
            with_for_update=bloquear or None,
            populate_existing=bloquear,
        )

    @staticmethod
    def buscar_vigente(
        db: Session, proveedor_id: int, numero_factura: str
    ) -> FacturaCompra | None:
        """
        Factura no anulada de ese proveedor con ese número (ya
        normalizado). Misma expresión que el índice único.
        """
        sentencia = select(FacturaCompra).where(
            FacturaCompra.proveedor_id == proveedor_id,
            func.ltrim(func.translate(FacturaCompra.numero_factura, ". ", ""), "0") == numero_factura,
            FacturaCompra.estado != "anulada",
        )
        return db.scalar(sentencia)

    @staticmethod
    def obtener_resumen(db: Session) -> dict:
        """Cuenta todas las facturas, pero suma solo las no anuladas."""
        vigente = FacturaCompra.estado != "anulada"

        def sumar(columna):
            return func.coalesce(func.sum(columna).filter(vigente), 0)

        fila = db.execute(
            select(
                func.count(FacturaCompra.id),
                sumar(FacturaCompra.monto_neto),
                sumar(FacturaCompra.iva),
                sumar(FacturaCompra.monto_total),
                func.count(FacturaCompra.id).filter(FacturaCompra.estado == "pendiente"),
            )
        ).one()
        claves = (
            "cantidad_facturas",
            "total_neto",
            "total_iva",
            "total_facturado",
            "pendientes",
        )
        return dict(zip(claves, map(int, fila)))

    @staticmethod
    def contar_lineas(db: Session) -> dict[int, int]:
        """{factura_id: cantidad de líneas}"""
        sentencia = select(
            FacturaDetalle.factura_id, func.count(FacturaDetalle.id)
        ).where(FacturaDetalle.cantidad > 0).group_by(FacturaDetalle.factura_id)
        return dict(tuple(fila) for fila in db.execute(sentencia))

    @staticmethod
    def listar_pendientes_hasta(db: Session, limite: date) -> list[FacturaCompra]:
        """Sin pagar y con vencimiento hasta `limite`, incluidas las vencidas."""
        sentencia = (
            select(FacturaCompra)
            .where(
                FacturaCompra.estado == "pendiente",
                FacturaCompra.fecha_vencimiento <= limite,
            )
            .order_by(FacturaCompra.fecha_vencimiento)
        )
        return list(db.scalars(sentencia).all())

    @staticmethod
    def _ultimas_compras(db: Session) -> list[tuple[int, int, int, int]]:
        """
        [(producto, costo unitario, neto y total de esa factura)] de la última
        compra vigente de cada producto.
        """
        sentencia = (
            select(
                FacturaDetalle.producto_id,
                FacturaDetalle.costo_unitario,
                FacturaCompra.monto_neto,
                FacturaCompra.monto_total,
            )
            .join(FacturaCompra, FacturaCompra.id == FacturaDetalle.factura_id)
            .where(FacturaCompra.estado != "anulada", FacturaDetalle.cantidad > 0)
            .distinct(FacturaDetalle.producto_id)
            .order_by(
                FacturaDetalle.producto_id,
                FacturaCompra.fecha_emision.desc(),
                FacturaDetalle.id.desc(),
            )
        )
        return [tuple(fila) for fila in db.execute(sentencia)]

    @staticmethod
    def ultimo_costo(db: Session) -> dict[int, int]:
        """{producto_id: costo unitario de su última compra, como en la factura}."""
        return {
            producto_id: costo
            for producto_id, costo, _, _ in FacturaRepository._ultimas_compras(db)
        }

    @staticmethod
    def ultimo_costo_con_iva(db: Session) -> dict[int, int]:
        """
        Lo mismo, sumando el IVA de esa factura: el precio de venta también lo
        incluye.
        """
        return {
            producto_id: round(costo * total / neto) if neto else costo
            for producto_id, costo, neto, total in FacturaRepository._ultimas_compras(db)
        }

    @staticmethod
    def listar_detalles(db: Session, factura_id: int) -> list[FacturaDetalle]:
        sentencia = (
            select(FacturaDetalle)
            .where(FacturaDetalle.factura_id == factura_id, FacturaDetalle.cantidad > 0)
            .order_by(FacturaDetalle.id)
        )
        return list(db.scalars(sentencia).all())

    @staticmethod
    def unidades_vendidas(db: Session, detalle_ids) -> dict[int, int]:
        """{id de la línea: unidades suyas en ventas no anuladas}."""
        db.flush()
        sentencia = (
            select(VentaConsumo.factura_detalle_id, func.sum(VentaConsumo.cantidad))
            .join(VentaDetalle, VentaDetalle.id == VentaConsumo.venta_detalle_id)
            .join(Venta, Venta.id == VentaDetalle.venta_id)
            .where(
                VentaConsumo.factura_detalle_id.in_(detalle_ids),
                Venta.estado != "anulada",
            )
            .group_by(VentaConsumo.factura_detalle_id)
        )
        return {detalle: int(unidades) for detalle, unidades in db.execute(sentencia)}

    @staticmethod
    def corregir_costo_de_ventas(db: Session, detalle_id: int, costo: int) -> None:
        """
        Pasa el costo corregido de un lote a las ventas que ya salieron de él,
        y vuelve a sumar el costo de esas líneas de venta.
        """
        db.flush()
        db.execute(
            update(VentaConsumo)
            .where(VentaConsumo.factura_detalle_id == detalle_id)
            .values(costo_unitario=costo)
        )
        lineas = select(VentaConsumo.venta_detalle_id).where(
            VentaConsumo.factura_detalle_id == detalle_id
        )
        suma = (
            select(func.sum(VentaConsumo.cantidad * VentaConsumo.costo_unitario))
            .where(VentaConsumo.venta_detalle_id == VentaDetalle.id)
            .scalar_subquery()
        )
        db.execute(
            update(VentaDetalle).where(VentaDetalle.id.in_(lineas)).values(costo_total=suma)
        )

    @staticmethod
    def agregar_cambio(db: Session, factura_id: int, usuario_id: int, detalle: str) -> None:
        db.add(FacturaCambio(factura_id=factura_id, usuario_id=usuario_id, detalle=detalle))

    @staticmethod
    def listar_cambios(db: Session, factura_id: int) -> list[tuple[FacturaCambio, str]]:
        """[(cambio, nombre de quien lo hizo)], del más nuevo al más antiguo."""
        db.flush()
        sentencia = (
            select(FacturaCambio, Usuario.nombre)
            .join(Usuario, Usuario.id == FacturaCambio.usuario_id)
            .where(FacturaCambio.factura_id == factura_id)
            .order_by(FacturaCambio.id.desc())
        )
        return [tuple(fila) for fila in db.execute(sentencia)]

    @staticmethod
    def ultimo_cambio(db: Session, factura_id: int) -> int:
        db.flush()
        return db.scalar(
            select(func.coalesce(func.max(FacturaCambio.id), 0)).where(
                FacturaCambio.factura_id == factura_id
            )
        )

    @staticmethod
    def cambiar_estado(db: Session, factura: FacturaCompra, nuevo_estado: str) -> FacturaCompra:
        factura.estado = nuevo_estado
        return factura

    @staticmethod
    def listar_por_proveedor(db: Session, proveedor_id: int) -> list[FacturaCompra]:
        """
        Historial de facturas de un proveedor específico, de la más
        reciente a la más antigua — usado por el módulo de detalle de
        Proveedores (app/routes/proveedores.py).
        """
        sentencia = (
            select(FacturaCompra)
            .where(FacturaCompra.proveedor_id == proveedor_id)
            .order_by(FacturaCompra.fecha_emision.desc(), FacturaCompra.id.desc())
        )
        return list(db.scalars(sentencia).all())

    # ------------------------------------------------------------------
    # Lado FIFO: consulta de lotes disponibles para un producto.
    # Los consume LoteService, que es quien decide el costo de cada venta.
    # ------------------------------------------------------------------

    @staticmethod
    def listar_lotes_disponibles(db: Session, producto_id: int) -> list[FacturaDetalle]:
        """
        Lotes con saldo > 0 para un producto, del más antiguo al más
        nuevo (orden FIFO real: por fecha de emisión de la factura, y
        como desempate el id del detalle).
        """
        db.flush()
        sentencia = (
            select(FacturaDetalle)
            .join(FacturaCompra, FacturaDetalle.factura_id == FacturaCompra.id)
            .where(
                FacturaDetalle.producto_id == producto_id,
                FacturaDetalle.cantidad_disponible > 0,
                FacturaCompra.estado != "anulada",
            )
            .order_by(FacturaCompra.fecha_emision.asc(), FacturaDetalle.id.asc())
            .execution_options(populate_existing=True)
        )
        return list(db.scalars(sentencia).all())

    @staticmethod
    def valorizar_stock_fifo(db: Session, producto_id: int) -> dict:
        """
        Suma cuánto stock queda "vivo" en lotes FIFO para un producto
        y a qué costo total — útil para un reporte de valorización de
        inventario más preciso que costo_unitario * stock (que en
        Producto es solo el último costo cargado, no un promedio ni
        un FIFO real).
        """
        lotes = FacturaRepository.listar_lotes_disponibles(db, producto_id)

        unidades = sum(lote.cantidad_disponible for lote in lotes)
        valor_total = sum(
            lote.cantidad_disponible * lote.costo_unitario for lote in lotes
        )

        return {
            "producto_id": producto_id,
            "unidades_en_lotes": unidades,
            "valor_total_fifo": valor_total,
            "lotes": lotes,
        }
