import re
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.factura import FacturaCompra, FacturaDetalle
from app.repositories.factura_repository import FacturaRepository
from app.repositories.producto_repository import ProductoRepository
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.inventario_service import InventarioService
from app.services.lote_service import LoteService

# Topes contra errores de tecleo. La pantalla los lee desde aquí.
MAX_CANTIDAD = 10_000
MAX_COSTO_UNITARIO = 1_000_000
MAX_TOTAL = 100_000_000

INDICE_FACTURA_UNICA = "uq_facturas_compra_proveedor_numero_vigente"


def _miles(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def _entero(valor) -> int:
    """Convierte sin truncar: 2.5 se rechaza, no se guarda como 2."""
    if isinstance(valor, bool) or (isinstance(valor, float) and not valor.is_integer()):
        raise ValueError
    return int(valor)


class FacturaService:
    """
    FacturaService.crear_factura() es una única transacción: cabecera
    + líneas + un movimiento de inventario "entrada" por cada línea,
    todo o nada — mismo criterio de la sección 9 del roadmap ya
    aplicado en VentaService.crear_venta().

    Metodología FIFO: cada línea de la factura (FacturaDetalle) es un
    lote independiente, con su propio costo_unitario y su propia
    cantidad_disponible. No se promedia el costo del producto ni se
    mezcla con lotes de otras facturas. Las ventas y mermas descuentan
    de estos lotes empezando por el de fecha_emision más antigua (ver
    LoteService).
    """

    @staticmethod
    def normalizar_numero(numero_factura: str) -> str:
        """Deja solo el número: " 00.100 " y "100" son la misma factura."""
        numero = re.sub(r"[\s.]", "", numero_factura or "").lstrip("0")
        if not re.fullmatch(r"[0-9]{1,10}", numero):
            raise ValueError(
                "El número de factura debe tener solo números, hasta 10 cifras."
            )
        return numero

    @staticmethod
    def buscar_duplicada(
        db: Session, proveedor_id: int, numero_factura: str
    ) -> FacturaCompra | None:
        return FacturaRepository.buscar_vigente(
            db, proveedor_id, FacturaService.normalizar_numero(numero_factura)
        )

    @staticmethod
    def mensaje_duplicada(factura: FacturaCompra) -> str:
        return (
            f"Ya ingresaste la factura Nº{factura.numero_factura} de este proveedor: "
            f"emitida el {factura.fecha_emision:%d-%m-%Y}, "
            f"por ${_miles(factura.monto_total)}, {factura.estado}. "
            "Si la primera quedó mal, anúlala y vuelve a ingresarla."
        )

    @staticmethod
    def obtener_resumen(db: Session) -> dict:
        return FacturaRepository.obtener_resumen(db)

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
        if proveedor.estado != "activo":
            raise ValueError(
                f"{proveedor.nombre} está desactivado. Reactívalo en Proveedores."
            )

        numero_factura = FacturaService.normalizar_numero(numero_factura)
        duplicada = FacturaRepository.buscar_vigente(db, proveedor_id, numero_factura)
        if duplicada is not None:
            raise ValueError(FacturaService.mensaje_duplicada(duplicada))

        if not detalles:
            raise ValueError("La factura debe tener al menos una línea de producto.")

        if not 0 <= porcentaje_iva <= 100:
            raise ValueError("El porcentaje de IVA debe estar entre 0 y 100.")

        lineas: list[dict] = []
        monto_neto = 0

        for linea in detalles:
            try:
                producto_id = _entero(linea["producto_id"])
                cantidad = _entero(linea["cantidad"])
                costo_unitario = _entero(linea["costo_unitario"])
            except (KeyError, TypeError, ValueError, OverflowError):
                raise ValueError(
                    "Las cantidades y los costos deben ser números enteros."
                )

            if cantidad <= 0:
                raise ValueError("La cantidad de cada línea debe ser mayor a cero.")
            if costo_unitario < 0:
                raise ValueError("El costo unitario no puede ser negativo.")
            if cantidad > MAX_CANTIDAD:
                raise ValueError(
                    f"Cada línea admite hasta {_miles(MAX_CANTIDAD)} unidades. "
                    "Revisa la cantidad."
                )
            if costo_unitario > MAX_COSTO_UNITARIO:
                raise ValueError(
                    f"El costo unitario admite hasta ${_miles(MAX_COSTO_UNITARIO)}. "
                    "Revisa el costo."
                )

            producto = ProductoRepository.obtener_por_id(db, producto_id)
            if producto is None or not producto.activo:
                raise ValueError(f"Producto #{producto_id} no existe o está desactivado.")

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

        if monto_total > MAX_TOTAL:
            raise ValueError(
                f"El total de la factura supera ${_miles(MAX_TOTAL)}. "
                "Revisa cantidades y costos."
            )

        # Todos de una vez y en orden, para no cruzarse con una venta.
        ProductoRepository.bloquear(db, [linea["producto_id"] for linea in lineas])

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

        # Si dos personas guardan la misma factura a la vez, ambas pasan la
        # consulta de arriba: quien decide es el índice único de la base.
        try:
            FacturaRepository.crear_encabezado(db, factura)
        except IntegrityError as error:
            db.rollback()
            if INDICE_FACTURA_UNICA not in str(error.orig):
                raise
            raise ValueError(
                f"La factura Nº{numero_factura} de este proveedor ya está ingresada."
            ) from error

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
        factura = FacturaRepository.obtener_por_id(db, factura_id, bloquear=True)
        if factura is None:
            raise ValueError("Factura no encontrada.")
        if factura.estado == "anulada":
            raise ValueError("Esta factura ya está anulada.")

        detalles = FacturaRepository.listar_detalles(db, factura_id)
        productos = ProductoRepository.bloquear(db, [d.producto_id for d in detalles])
        for producto in productos.values():
            LoteService.ajustar_al_stock(db, producto.id, producto.stock)

        for detalle in detalles:
            db.refresh(detalle)
            if detalle.cantidad_disponible < detalle.cantidad:
                salieron = detalle.cantidad - detalle.cantidad_disponible
                raise ValueError(
                    "Stock insuficiente: no se puede anular porque ya salió parte "
                    f"de esta compra ({productos[detalle.producto_id].nombre}: "
                    f"{salieron} de {detalle.cantidad})."
                )

        for detalle in detalles:
            # El lote se vacía antes de bajar el stock, para no descontar
            # de los lotes de otras facturas.
            detalle.cantidad_disponible = 0
            InventarioService._aplicar_movimiento(
                db,
                producto_id=detalle.producto_id,
                tipo="salida",
                cantidad=detalle.cantidad,
                usuario_id=usuario_id,
                motivo=f"Anulación factura Nº{factura.numero_factura}",
            )

        FacturaRepository.cambiar_estado(db, factura, "anulada")

        db.commit()
        db.refresh(factura)
        return factura
