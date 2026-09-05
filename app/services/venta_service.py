from datetime import date

from sqlalchemy.orm import Session

from app.models.caja import CajaMovimiento
from app.models.venta import Venta, VentaDetalle
from app.repositories.caja_repository import (
    CajaMovimientoRepository,
    CajaSesionRepository,
)
from app.repositories.producto_repository import ProductoRepository
from app.repositories.venta_repository import VentaRepository
from app.services.inventario_service import InventarioService


METODOS_PAGO_VALIDOS = {"efectivo", "debito", "credito", "transferencia"}


class VentaService:
    @staticmethod
    def crear_venta(
        db: Session,
        items: list[dict],
        metodo_pago: str,
        usuario_id: int,
        descuento: int = 0,
        monto_recibido: int | None = None,
    ) -> Venta:
        # 1. Validar caja abierta
        sesion = CajaSesionRepository.obtener_abierta(db)
        if sesion is None:
            raise ValueError("No hay una caja abierta. Abre caja antes de vender.")

        # 2. Validar forma de pago
        if metodo_pago not in METODOS_PAGO_VALIDOS:
            raise ValueError(f"Método de pago inválido: {metodo_pago!r}.")

        # 3. Validar carrito
        if not items:
            raise ValueError("El carrito está vacío.")

        if descuento < 0:
            raise ValueError("El descuento no puede ser negativo.")

        # 4. Validar productos y stock, recalculando precios desde la
        #    base de datos (nunca desde lo que envía el navegador).
        lineas: list[tuple] = []
        subtotal = 0

        for item in items:
            try:
                producto_id = int(item["producto_id"])
                cantidad = int(item["cantidad"])
            except (KeyError, TypeError, ValueError):
                raise ValueError("Carrito con formato inválido.")

            if cantidad <= 0:
                raise ValueError("La cantidad de cada producto debe ser mayor a 0.")

            producto = ProductoRepository.obtener_por_id(db, producto_id)

            if producto is None or not producto.activo:
                raise ValueError(f"El producto #{producto_id} no existe o está inactivo.")

            if producto.stock < cantidad:
                raise ValueError(
                    f"Stock insuficiente para {producto.nombre}: "
                    f"hay {producto.stock} y se piden {cantidad}."
                )

            precio_unitario = producto.precio
            subtotal_linea = precio_unitario * cantidad
            subtotal += subtotal_linea

            lineas.append((producto, cantidad, precio_unitario, subtotal_linea))

        total = subtotal - descuento

        if total < 0:
            raise ValueError("El descuento no puede ser mayor que el subtotal.")

        # 5. Validar pago en efectivo
        if metodo_pago == "efectivo":
            if monto_recibido is None or monto_recibido < total:
                raise ValueError(
                    "El monto recibido en efectivo es insuficiente."
                )

        # 6. Registrar todo en una sola transacción.
        #    `numero_boleta` NO se setea acá: PostgreSQL lo asigna
        #    solo desde `boleta_numero_seq` (server_default en el
        #    modelo) al hacer flush/commit, y el `db.refresh(venta)`
        #    final lo deja disponible en el objeto Python.
        venta = Venta(
            usuario_id=usuario_id,
            caja_sesion_id=sesion.id,
            subtotal=subtotal,
            descuento=descuento,
            total=total,
            metodo_pago=metodo_pago,
            monto_recibido=monto_recibido,
            estado="completada",
        )
        VentaRepository.crear_encabezado(db, venta)

        for producto, cantidad, precio_unitario, subtotal_linea in lineas:
            detalle = VentaDetalle(
                venta_id=venta.id,
                producto_id=producto.id,
                cantidad=cantidad,
                precio_unitario=precio_unitario,
                subtotal=subtotal_linea,
            )
            VentaRepository.agregar_detalle(db, detalle)

            # Descuenta stock dentro de la MISMA transacción (sin commit
            # propio: ver InventarioService._aplicar_movimiento).
            InventarioService._aplicar_movimiento(
                db,
                producto_id=producto.id,
                tipo="salida",
                cantidad=cantidad,
                usuario_id=usuario_id,
                motivo=f"Venta #{venta.id}",
            )

        movimiento_caja = CajaMovimiento(
            caja_sesion_id=sesion.id,
            tipo_movimiento="VENTA",
            origen="venta",
            referencia_id=venta.id,
            monto=total,
            fecha=date.today(),
            descripcion=f"Venta #{venta.id} — {metodo_pago}",
        )
        CajaMovimientoRepository.crear(db, movimiento_caja)

        try:
            db.commit()
        except Exception:
            db.rollback()
            raise

        db.refresh(venta)  # trae numero_boleta ya asignado por la secuencia

        return venta

    @staticmethod
    def anular_venta(
        db: Session,
        venta_id: int,
        usuario_id: int,
        motivo: str | None = None,
    ) -> Venta:
        """
        Anula una venta ya completada: revierte el stock de cada línea
        (movimiento de tipo "entrada", trazable en el historial de
        inventario) y registra un movimiento de caja negativo que
        compensa el ingreso original. Nunca borra la venta ni sus
        detalles — solo cambia `estado` a "anulada" (sección 8, punto
        10 del Prompt Maestro: no eliminar físicamente).
        """

        venta = VentaRepository.obtener_por_id(db, venta_id)

        if venta is None:
            raise ValueError("Venta no encontrada.")

        if venta.estado != "completada":
            raise ValueError(
                f"La venta #{venta.id} ya está en estado "
                f"'{venta.estado}' y no puede anularse de nuevo."
            )

        detalles = VentaRepository.listar_detalles(db, venta.id)

        if not detalles:
            raise ValueError(
                f"La venta #{venta.id} no tiene detalle registrado; "
                "no se puede anular de forma segura."
            )

        for detalle in detalles:
            InventarioService._aplicar_movimiento(
                db,
                producto_id=detalle.producto_id,
                tipo="entrada",
                cantidad=detalle.cantidad,
                usuario_id=usuario_id,
                motivo=f"Anulación venta #{venta.id}",
            )

        descripcion = f"Anulación venta #{venta.id}"
        if motivo:
            descripcion += f" — {motivo}"

        movimiento_caja = CajaMovimiento(
            caja_sesion_id=venta.caja_sesion_id,
            tipo_movimiento="ANULACION_VENTA",
            origen="venta",
            referencia_id=venta.id,
            monto=-venta.total,
            fecha=date.today(),
            descripcion=descripcion,
        )
        CajaMovimientoRepository.crear(db, movimiento_caja)

        venta.estado = "anulada"

        try:
            db.commit()
        except Exception:
            db.rollback()
            raise

        db.refresh(venta)

        return venta
