from datetime import date

from sqlalchemy.orm import Session

from app.models.factura import FacturaCompra, FacturaDetalle
from app.repositories.factura_repository import FacturaRepository
from app.repositories.producto_repository import ProductoRepository
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.inventario_service import InventarioService


class FacturaService:
    """
    FacturaService.crear_factura() es una única transacción: cabecera
    + líneas + un movimiento de inventario "entrada" por cada línea,
    todo o nada — mismo criterio de la sección 9 del roadmap ya
    aplicado en VentaService.crear_venta().

    Metodología FIFO: cada línea de la factura (FacturaDetalle) es un
    lote independiente, con su propio costo_unitario y su propia
    cantidad_disponible. No se promedia el costo del producto ni se
    mezcla con lotes de otras facturas — quien consuma stock más
    adelante (Ventas, mermas, etc.) debe descontar de estos lotes
    empezando por el de fecha_emision más antigua
    (FacturaRepository.listar_lotes_disponibles ya deja esa consulta
    lista). Esta entrega solo cubre el lado de ENTRADA (registrar la
    factura); el lado de consumo queda documentado pero no se
    implementa acá para no tocar VentaService ni otros módulos ya
    conectados.
    """

    @staticmethod
    def crear_factura(
        db: Session,
        proveedor_id: int,
        numero_factura: str,
        rut_empresa: str,
        fecha_emision: date,
        detalles: list[dict],  # [{"producto_id": int, "cantidad": int, "costo_unitario": int}, ...]
        usuario_id: int,
        fecha_vencimiento: date | None = None,
        porcentaje_iva: float = 19.0,
    ) -> FacturaCompra:
        proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
        if proveedor is None:
            raise ValueError("Proveedor no encontrado.")

        if not detalles:
            raise ValueError("La factura debe tener al menos una línea de producto.")

        if porcentaje_iva < 0:
            raise ValueError("El porcentaje de IVA no puede ser negativo.")

        lineas: list[dict] = []
        monto_neto = 0

        for linea in detalles:
            try:
                producto_id = int(linea["producto_id"])
                cantidad = int(linea["cantidad"])
                costo_unitario = int(linea["costo_unitario"])
            except (KeyError, TypeError, ValueError):
                raise ValueError("Línea de factura con formato inválido.")

            if cantidad <= 0:
                raise ValueError("La cantidad de cada línea debe ser mayor a cero.")
            if costo_unitario < 0:
                raise ValueError("El costo unitario no puede ser negativo.")

            producto = ProductoRepository.obtener_por_id(db, producto_id)
            if producto is None:
                raise ValueError(f"Producto #{producto_id} no encontrado.")

            subtotal = cantidad * costo_unitario
            monto_neto += subtotal

            lineas.append(
                {
                    "producto_id": producto_id,
                    "cantidad": cantidad,
                    "costo_unitario": costo_unitario,
                    "subtotal": subtotal,
                }
            )

        iva = round(monto_neto * (porcentaje_iva / 100))
        monto_total = monto_neto + iva

        factura = FacturaCompra(
            proveedor_id=proveedor_id,
            numero_factura=numero_factura,
            rut_empresa=rut_empresa,
            fecha_emision=fecha_emision,
            fecha_vencimiento=fecha_vencimiento,
            monto_neto=monto_neto,
            iva=iva,
            monto_total=monto_total,
            estado="pendiente",
        )

        FacturaRepository.crear_encabezado(db, factura)

        for linea in lineas:
            detalle = FacturaDetalle(
                factura_id=factura.id,
                producto_id=linea["producto_id"],
                cantidad=linea["cantidad"],
                costo_unitario=linea["costo_unitario"],
                subtotal=linea["subtotal"],
                cantidad_disponible=linea["cantidad"],  # el lote FIFO nace completo
            )
            FacturaRepository.agregar_detalle(db, detalle)

            # Entra al inventario en el mismo commit que la factura. Si
            # en algún momento decides que el stock solo debe entrar
            # cuando la factura pasa a "pagada" (en vez de al momento
            # de registrarla), este bloque se mueve a un nuevo método
            # FacturaService.marcar_pagada() — es una decisión de
            # negocio, no técnica, y no la asumí por ti.
            InventarioService._aplicar_movimiento(
                db,
                producto_id=linea["producto_id"],
                tipo="entrada",
                cantidad=linea["cantidad"],
                usuario_id=usuario_id,
                motivo=f"Compra factura Nº{numero_factura}",
            )

        db.commit()
        db.refresh(factura)

        return factura

    @staticmethod
    def listar_todas(db: Session) -> list[FacturaCompra]:
        return FacturaRepository.listar_todas(db)

    @staticmethod
    def obtener_con_detalle(db: Session, factura_id: int):
        factura = FacturaRepository.obtener_por_id(db, factura_id)
        if factura is None:
            return None, []
        detalles = FacturaRepository.listar_detalles(db, factura_id)
        return factura, detalles

    @staticmethod
    def listar_por_proveedor(db: Session, proveedor_id: int) -> list[FacturaCompra]:
        return FacturaRepository.listar_por_proveedor(db, proveedor_id)

    @staticmethod
    def marcar_pagada(db: Session, factura_id: int) -> FacturaCompra:
        factura = FacturaRepository.obtener_por_id(db, factura_id)
        if factura is None:
            raise ValueError("Factura no encontrada.")
        if factura.estado == "anulada":
            raise ValueError("No se puede marcar como pagada una factura anulada.")

        FacturaRepository.cambiar_estado(db, factura, "pagada")
        db.commit()
        db.refresh(factura)
        return factura

    @staticmethod
    def anular_factura(db: Session, factura_id: int, usuario_id: int) -> FacturaCompra:
        """
        Anula una factura ya registrada: revierte el stock que había
        entrado por cada línea (movimiento "salida" con el mismo
        criterio de reversa que ya usaste al anular ventas) y deja
        cada lote FIFO en cantidad_disponible = 0, para que no se siga
        ofreciendo para consumo futuro. No hace DELETE físico — mismo
        criterio de todo el proyecto (nunca borrar filas ya guardadas).
        """
        factura = FacturaRepository.obtener_por_id(db, factura_id)
        if factura is None:
            raise ValueError("Factura no encontrada.")
        if factura.estado == "anulada":
            raise ValueError("Esta factura ya está anulada.")

        detalles = FacturaRepository.listar_detalles(db, factura_id)

        # Nota: esto asume que nadie consumió todavía stock de estos
        # lotes (no hay módulo de salida FIFO implementado aún). El
        # día que Ventas u otro módulo empiece a descontar de
        # `cantidad_disponible`, esta reversa debe revisarse: no
        # correspondería devolver `detalle.cantidad` completa si parte
        # ya se vendió, sino solo `detalle.cantidad_disponible`.
        for detalle in detalles:
            InventarioService._aplicar_movimiento(
                db,
                producto_id=detalle.producto_id,
                tipo="salida",
                cantidad=detalle.cantidad,
                usuario_id=usuario_id,
                motivo=f"Anulación factura Nº{factura.numero_factura}",
            )
            detalle.cantidad_disponible = 0

        FacturaRepository.cambiar_estado(db, factura, "anulada")

        db.commit()
        db.refresh(factura)
        return factura
