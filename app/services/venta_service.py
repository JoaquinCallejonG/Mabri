import re

from sqlalchemy.orm import Session

from app.core.fechas import hoy
from app.models.caja import CajaMovimiento
from app.models.factura import FacturaDetalle
from app.models.venta import Venta, VentaConsumo, VentaDetalle
from app.repositories.caja_repository import (
    CajaMovimientoRepository,
    CajaSesionRepository,
)
from app.repositories.cliente_repository import ClienteRepository
from app.repositories.producto_repository import ProductoRepository
from app.repositories.venta_repository import VentaRepository
from app.services.caja_service import CajaService, pesos, validar_tope
from app.services.inventario_service import InventarioService
from app.services.lote_service import LoteService


METODOS_PAGO_VALIDOS = {"efectivo", "debito", "credito", "transferencia"}
MAX_MOTIVO = 200


def redondear_efectivo(total: int) -> int:
    """
    No hay monedas de $1 ni de $5: el total en efectivo termina en 0. De 1 a 5
    baja y de 6 a 9 sube. caja.js hace la misma cuenta para mostrarla.
    """
    resto = total % 10
    return total - resto if resto <= 5 else total - resto + 10


class VentaService:
    @staticmethod
    def crear_venta(
        db: Session,
        items: list[dict],
        metodo_pago: str,
        usuario_id: int,
        descuento: int = 0,
        monto_recibido: int | None = None,
        cliente_id: int | None = None,
        total_mostrado: int | None = None,
        clave_cobro: str | None = None,
    ) -> Venta:
        """
        `total_mostrado` es lo que vio el cajero: no se usa para cobrar, solo
        para no guardar otro monto sin avisar. `clave_cobro` identifica el
        cobro: si llega repetido, devuelve la venta que ya se guardó.
        """
        if clave_cobro is not None and not re.fullmatch(r"[0-9a-f]{32}", clave_cobro):
            raise ValueError("El cobro llegó con un formato inválido.")

        # 1. Validar caja abierta. Queda reservada hasta el commit, para que
        #    nadie cierre el turno a mitad de la venta.
        sesion = CajaSesionRepository.obtener_abierta(db, bloquear=True)

        # Con la caja reservada, el mismo cobro enviado dos veces a la vez
        # también pasa de a uno.
        if clave_cobro and (
            repetida := VentaRepository.obtener_por_clave(db, clave_cobro)
        ):
            db.rollback()  # suelta la caja
            return repetida

        if sesion is None:
            raise ValueError("No hay una caja abierta. Abre caja antes de vender.")

        # 2. Validar forma de pago
        if metodo_pago not in METODOS_PAGO_VALIDOS:
            raise ValueError(f"Método de pago inválido: {metodo_pago!r}.")

        # El cliente es opcional; si viene, debe existir y estar activo.
        if cliente_id is not None:
            cliente = ClienteRepository.obtener_por_id(db, cliente_id)
            if cliente is None or not cliente.activo:
                raise ValueError("El cliente elegido no existe o está desactivado.")

        # 3. Validar carrito
        if not isinstance(items, list) or not items:
            raise ValueError("El carrito está vacío.")

        if descuento < 0:
            raise ValueError("El descuento no puede ser negativo.")

        # 4. Validar productos y stock, recalculando precios desde la
        #    base de datos (nunca desde lo que envía el navegador).
        #    Los productos quedan reservados: otra venta simultánea espera
        #    y ve el stock que dejó esta.
        pedidos: list[tuple[int, int]] = []

        for item in items:
            try:
                producto_id = int(item["producto_id"])
                cantidad = int(item["cantidad"])
                if cantidad != item["cantidad"]:  # 1.9 no se guarda como 1
                    raise ValueError
            except (KeyError, TypeError, ValueError, OverflowError):
                raise ValueError("Carrito con formato inválido.")

            if cantidad <= 0:
                raise ValueError("La cantidad de cada producto debe ser mayor a 0.")

            pedidos.append((producto_id, cantidad))

        productos = ProductoRepository.bloquear(db, [p for p, _ in pedidos])
        lineas: list[tuple] = []
        subtotal = 0

        for producto_id, cantidad in pedidos:
            producto = productos.get(producto_id)

            if producto is None or not producto.activo:
                raise ValueError(f"El producto #{producto_id} no existe o está inactivo.")

            if producto.precio <= 0:
                raise ValueError(
                    f"{producto.nombre} no tiene precio. Un administrador debe "
                    "ponérselo en Productos antes de venderlo."
                )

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

        redondeo = 0
        if metodo_pago == "efectivo":
            redondeo = redondear_efectivo(total) - total
            total += redondeo

        validar_tope(total)

        if total_mostrado is not None and total_mostrado != total:
            raise ValueError(
                f"El total cambió de {pesos(total_mostrado)} a {pesos(total)} porque "
                "se modificó un precio. No se cobró nada: revisa el carrito y "
                "cobra de nuevo."
            )

        # 5. Validar pago en efectivo
        if metodo_pago == "efectivo":
            if monto_recibido is None or monto_recibido < total:
                raise ValueError(
                    "El monto recibido en efectivo es insuficiente."
                )
            validar_tope(monto_recibido)
        else:
            monto_recibido = None  # solo tiene sentido en efectivo

        # 6. Registrar todo en una sola transacción.
        #    `numero_boleta` NO se setea acá: PostgreSQL lo asigna
        #    solo desde `boleta_numero_seq` (server_default en el
        #    modelo) al hacer flush/commit, y el `db.refresh(venta)`
        #    final lo deja disponible en el objeto Python.
        venta = Venta(
            usuario_id=usuario_id,
            caja_sesion_id=sesion.id,
            cliente_id=cliente_id,
            subtotal=subtotal,
            descuento=descuento,
            redondeo=redondeo,
            total=total,
            metodo_pago=metodo_pago,
            monto_recibido=monto_recibido,
            estado="completada",
            clave_cobro=clave_cobro,
        )
        VentaRepository.crear_encabezado(db, venta)

        for producto, cantidad, precio_unitario, subtotal_linea in lineas:
            # Primero los lotes (costo FIFO), después el stock.
            consumos = LoteService.consumir(db, producto, cantidad)

            detalle = VentaDetalle(
                venta_id=venta.id,
                producto_id=producto.id,
                cantidad=cantidad,
                precio_unitario=precio_unitario,
                subtotal=subtotal_linea,
                costo_total=sum(unidades * costo for _, unidades, costo in consumos),
            )
            VentaRepository.agregar_detalle(db, detalle)

            for lote, unidades, costo in consumos:
                db.add(
                    VentaConsumo(
                        venta_detalle_id=detalle.id,
                        factura_detalle_id=lote.id if lote else None,
                        cantidad=unidades,
                        costo_unitario=costo,
                    )
                )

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
            fecha=hoy(),
            descripcion=f"Venta #{venta.id} — {metodo_pago}",
            usuario_id=usuario_id,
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
        motivo: str,
        solo_turno_actual: bool = False,
    ) -> Venta:
        """
        Anula una venta ya completada: revierte el stock de cada línea
        (movimiento de tipo "entrada", trazable en el historial de
        inventario) y registra un movimiento de caja negativo que
        compensa el ingreso original. El movimiento va al turno abierto
        ahora, que es de donde sale el dinero: si la venta era de un
        turno ya cerrado, ese cierre no cambia. Nunca borra la venta ni sus
        detalles — solo cambia `estado` a "anulada" (sección 8, punto
        10 del Prompt Maestro: no eliminar físicamente).
        """
        motivo = (motivo or "").strip()
        if not motivo:
            raise ValueError("Escribe el motivo para anular la venta.")
        motivo = motivo[:MAX_MOTIVO]

        sesion = CajaSesionRepository.obtener_abierta(db, bloquear=True)
        if sesion is None:
            raise ValueError("No hay una caja abierta. Abre caja antes de anular.")

        venta = VentaRepository.obtener_por_id(db, venta_id, bloquear=True)

        if venta is None:
            raise ValueError("Venta no encontrada.")

        if solo_turno_actual and venta.caja_sesion_id != sesion.id:
            raise ValueError(
                f"La boleta N° {venta.numero_boleta} es de otro turno. "
                "Solo un administrador puede anularla."
            )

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

        if venta.metodo_pago == "efectivo":
            CajaService.exigir_efectivo(db, sesion, venta.total)

        ProductoRepository.bloquear(db, [d.producto_id for d in detalles])

        for detalle in detalles:
            InventarioService._aplicar_movimiento(
                db,
                producto_id=detalle.producto_id,
                tipo="entrada",
                cantidad=detalle.cantidad,
                usuario_id=usuario_id,
                motivo=f"Anulación venta #{venta.id}",
            )

        # Cada unidad vuelve al lote del que salió.
        for consumo in VentaRepository.listar_consumos(db, venta.id):
            if consumo.factura_detalle_id is not None:
                lote = db.get(
                    FacturaDetalle, consumo.factura_detalle_id, populate_existing=True
                )
                lote.cantidad_disponible += consumo.cantidad
                db.flush()

        movimiento_caja = CajaMovimiento(
            caja_sesion_id=sesion.id,
            tipo_movimiento="ANULACION_VENTA",
            origen="venta",
            referencia_id=venta.id,
            monto=-venta.total,
            fecha=hoy(),
            descripcion=f"Anulación venta #{venta.id} — {motivo}",
            usuario_id=usuario_id,
        )
        CajaMovimientoRepository.crear(db, movimiento_caja)

        venta.estado = "anulada"
        venta.motivo_anulacion = motivo

        try:
            db.commit()
        except Exception:
            db.rollback()
            raise

        db.refresh(venta)

        return venta

    @staticmethod
    def listar_turno(db: Session, caja_sesion_id: int) -> list[dict]:
        """Historial del turno, con las anuladas marcadas."""
        return VentaService._con_lineas(
            db,
            VentaRepository.listar_por_sesion(
                db, caja_sesion_id, incluir_anuladas=True
            ),
        )

    @staticmethod
    def listar_de_cliente(db: Session, cliente_id: int) -> list[dict]:
        return VentaService._con_lineas(
            db, VentaRepository.listar_por_cliente(db, cliente_id)
        )

    @staticmethod
    def buscar_boleta(db: Session, numero_boleta: int) -> dict | None:
        """Una venta de cualquier turno, por su número de boleta."""
        venta = VentaRepository.obtener_por_boleta(db, numero_boleta)
        return VentaService._con_lineas(db, [venta])[0] if venta else None

    @staticmethod
    def _con_lineas(db: Session, ventas: list[Venta]) -> list[dict]:
        lineas_por_venta: dict[int, list[dict]] = {venta.id: [] for venta in ventas}

        for detalle, nombre in VentaRepository.listar_lineas(db, list(lineas_por_venta)):
            lineas_por_venta[detalle.venta_id].append(
                {
                    "nombre": nombre,
                    "cantidad": detalle.cantidad,
                    "precio_unitario": detalle.precio_unitario,
                    "subtotal": detalle.subtotal,
                    "costo": detalle.costo_total,
                }
            )

        clientes = ClienteRepository.por_ids(
            db, {venta.cliente_id for venta in ventas if venta.cliente_id}
        )

        filas = []
        for venta in ventas:
            lineas = lineas_por_venta[venta.id]
            costos = [linea["costo"] for linea in lineas]
            filas.append(
                {
                    "id": venta.id,
                    "numero_boleta": venta.numero_boleta,
                    "fecha": venta.fecha_venta.strftime("%d/%m/%Y"),
                    "hora": venta.fecha_venta.strftime("%H:%M"),
                    "metodo_pago": venta.metodo_pago,
                    "cliente": (
                        clientes[venta.cliente_id].nombre if venta.cliente_id else ""
                    ),
                    "redondeo": venta.redondeo,
                    "total": venta.total,
                    "estado": venta.estado,
                    "motivo_anulacion": venta.motivo_anulacion,
                    "lineas": lineas,
                    # Vacío si la venta es anterior al registro de costos.
                    "costo": None if None in costos else sum(costos),
                }
            )

        return filas
