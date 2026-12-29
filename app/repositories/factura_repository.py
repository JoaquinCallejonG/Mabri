from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.factura import FacturaCompra, FacturaDetalle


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
    def obtener_por_id(db: Session, factura_id: int) -> FacturaCompra | None:
        return db.get(FacturaCompra, factura_id)

    @staticmethod
    def listar_detalles(db: Session, factura_id: int) -> list[FacturaDetalle]:
        sentencia = (
            select(FacturaDetalle)
            .where(FacturaDetalle.factura_id == factura_id)
            .order_by(FacturaDetalle.id)
        )
        return list(db.scalars(sentencia).all())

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
    # No se usa todavía en esta entrega (Facturas solo genera lotes,
    # no los consume), pero queda lista para cuando Ventas u otro
    # módulo implemente el costeo de salidas.
    # ------------------------------------------------------------------

    @staticmethod
    def listar_lotes_disponibles(db: Session, producto_id: int) -> list[FacturaDetalle]:
        """
        Lotes con saldo > 0 para un producto, del más antiguo al más
        nuevo (orden FIFO real: por fecha de emisión de la factura, y
        como desempate el id del detalle).
        """
        sentencia = (
            select(FacturaDetalle)
            .join(FacturaCompra, FacturaDetalle.factura_id == FacturaCompra.id)
            .where(
                FacturaDetalle.producto_id == producto_id,
                FacturaDetalle.cantidad_disponible > 0,
                FacturaCompra.estado != "anulada",
            )
            .order_by(FacturaCompra.fecha_emision.asc(), FacturaDetalle.id.asc())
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
