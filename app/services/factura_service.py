import re
from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.fechas import hoy
from app.models.factura import FacturaCompra, FacturaDetalle
from app.repositories.bodega_repository import BodegaRepository
from app.repositories.factura_repository import FacturaRepository
from app.repositories.producto_repository import ProductoRepository
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.bodega_service import BodegaService
from app.services.inventario_service import InventarioService
from app.services.lote_service import LoteService

# Topes contra errores de tecleo. La pantalla los lee desde aquí.
MAX_CANTIDAD = 10_000
MAX_COSTO_UNITARIO = 1_000_000
MAX_TOTAL = 100_000_000
# Cuánto puede alejarse el total impreso de lo que suman los productos.
MAX_AJUSTE_PORCENTAJE = 50
# Si el costo cambia más que esto desde la última compra, la pantalla pregunta.
CAMBIO_DE_COSTO_RARO = 30

# Fechas de emisión que parecen reales; fuera de esto es un error de tecleo.
DIAS_ATRAS = timedelta(days=5 * 365)
DIAS_ADELANTE = timedelta(days=31)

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
            "Si quedó mal, corrígela con el botón Corregir."
        )

    @staticmethod
    def obtener_resumen(db: Session) -> dict:
        return FacturaRepository.obtener_resumen(db)

    @staticmethod
    def _revisar_encabezado(
        db: Session,
        proveedor_id: int,
        numero_factura: str,
        rut_empresa: str,
        fecha_emision: date | None,
        fecha_vencimiento: date | None,
        factura: FacturaCompra | None = None,
    ) -> str:
        """Valida proveedor, número, RUT y fechas. Devuelve el número normalizado."""
        if len(rut_empresa) > 20:
            raise ValueError("El RUT de tu empresa admite hasta 20 caracteres.")
        proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
        if proveedor is None:
            raise ValueError("Proveedor no encontrado.")
        cambia_proveedor = factura is None or factura.proveedor_id != proveedor_id
        if cambia_proveedor and proveedor.estado != "activo":
            raise ValueError(
                f"{proveedor.nombre} está desactivado. Reactívalo en Proveedores."
            )
        if fecha_emision is None:
            raise ValueError("Falta la fecha de emisión.")
        # Un año mal tecleado cambia el orden FIFO y los vencimientos.
        cambia_fecha = factura is None or factura.fecha_emision != fecha_emision
        if cambia_fecha and not (
            hoy() - DIAS_ATRAS <= fecha_emision <= hoy() + DIAS_ADELANTE
        ):
            raise ValueError(
                f"Revisa el año de la fecha de emisión: {fecha_emision:%d/%m/%Y}."
            )
        if fecha_vencimiento is not None and fecha_vencimiento < fecha_emision:
            raise ValueError("El vencimiento no puede ser anterior a la emisión.")

        numero = FacturaService.normalizar_numero(numero_factura)
        duplicada = FacturaRepository.buscar_vigente(db, proveedor_id, numero)
        if duplicada is not None and (factura is None or duplicada.id != factura.id):
            raise ValueError(FacturaService.mensaje_duplicada(duplicada))
        return numero

    @staticmethod
    def _revisar_lineas(
        db: Session, detalles: list[dict], ya_en_factura: set[int] = frozenset()
    ) -> list[dict]:
        """
        Valida cada línea y calcula su subtotal. Un producto desactivado solo
        se acepta si la factura ya lo traía.
        """
        if not isinstance(detalles, list) or not detalles:
            raise ValueError("La factura debe tener al menos una línea de producto.")

        lineas = []
        for linea in detalles:
            try:
                producto_id = _entero(linea["producto_id"])
                cantidad = _entero(linea["cantidad"])
                costo_unitario = _entero(linea["costo_unitario"])
                detalle_id = linea.get("detalle_id")
                detalle_id = None if detalle_id is None else _entero(detalle_id)
            except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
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
            if producto is None or not (producto.activo or producto_id in ya_en_factura):
                raise ValueError(f"Producto #{producto_id} no existe o está desactivado.")

            lineas.append(
                {
                    "detalle_id": detalle_id,
                    "producto_id": producto_id,
                    "cantidad": cantidad,
                    "costo_unitario": costo_unitario,
                    "subtotal": cantidad * costo_unitario,
                }
            )
        return lineas

    @staticmethod
    def _calcular_montos(
        lineas: list[dict], porcentaje_iva: float, total_impreso: int | None
    ) -> dict[str, int]:
        """
        Neto, IVA, ajuste y total. Si se escribió el total impreso en la
        factura y no calza con neto + IVA, la diferencia queda como ajuste.
        """
        if not 0 <= porcentaje_iva <= 100:
            raise ValueError("El porcentaje de IVA debe estar entre 0 y 100.")

        neto = sum(linea["subtotal"] for linea in lineas)
        iva = round(neto * (porcentaje_iva / 100))
        ajuste = 0
        if total_impreso is not None:
            ajuste = total_impreso - neto - iva
            if abs(ajuste) * 100 > (neto + iva) * MAX_AJUSTE_PORCENTAJE:
                raise ValueError(
                    f"El total impreso (${_miles(total_impreso)}) está muy lejos de lo que "
                    f"suman los productos con IVA (${_miles(neto + iva)}). Revísalo."
                )

        total = neto + iva + ajuste
        if total > MAX_TOTAL:
            raise ValueError(
                f"El total de la factura supera ${_miles(MAX_TOTAL)}. "
                "Revisa cantidades y costos."
            )
        return {"monto_neto": neto, "iva": iva, "ajuste": ajuste, "monto_total": total}

    @staticmethod
    def _guardar_encabezado(db: Session, factura: FacturaCompra) -> None:
        # Si dos personas guardan la misma factura a la vez, ambas pasan la
        # consulta de duplicadas: quien decide es el índice único de la base.
        numero = factura.numero_factura
        try:
            FacturaRepository.crear_encabezado(db, factura)
        except IntegrityError as error:
            db.rollback()
            if INDICE_FACTURA_UNICA not in str(error.orig):
                raise
            raise ValueError(
                f"La factura Nº{numero} de este proveedor ya está ingresada."
            ) from error

    @staticmethod
    def porcentaje_iva(factura: FacturaCompra) -> float:
        """El porcentaje no se guarda: se deduce del neto y el IVA."""
        neto, iva = factura.monto_neto, factura.iva or 0
        for tasa in (19.0, 0.0):
            if round(neto * tasa / 100) == iva:
                return tasa
        return round(iva * 100 / neto, 1)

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
        total_impreso: int | None = None,
        bodega_id: int | None = None,  # None: queda en la sala de ventas
        archivo_path: str | None = None,
    ) -> FacturaCompra:
        numero_factura = FacturaService._revisar_encabezado(
            db, proveedor_id, numero_factura, rut_empresa, fecha_emision, fecha_vencimiento
        )
        lineas = FacturaService._revisar_lineas(db, detalles)
        montos = FacturaService._calcular_montos(lineas, porcentaje_iva, total_impreso)

        # Todos de una vez y en orden, para no cruzarse con una venta.
        ProductoRepository.bloquear(db, [linea["producto_id"] for linea in lineas])
        if bodega_id is not None:
            bodega = BodegaRepository.bloquear(db, [bodega_id]).get(bodega_id)
            if bodega is None or bodega.estado != "activo":
                raise ValueError("Esa bodega no existe o está desactivada.")

        factura = FacturaCompra(
            proveedor_id=proveedor_id,
            numero_factura=numero_factura,
            rut_empresa=rut_empresa,
            fecha_emision=fecha_emision,
            fecha_vencimiento=fecha_vencimiento,
            estado="pendiente",
            archivo_path=archivo_path,
            **montos,
        )
        FacturaService._guardar_encabezado(db, factura)

        for linea in lineas:
            FacturaService._agregar_lote(db, factura.id, linea)
            # El stock entra al registrar la factura, no al pagarla.
            InventarioService._aplicar_movimiento(
                db,
                producto_id=linea["producto_id"],
                tipo="entrada",
                cantidad=linea["cantidad"],
                usuario_id=usuario_id,
                motivo=f"Compra factura Nº{numero_factura}",
            )
            if bodega_id is not None:
                BodegaService._mover_por_factura(
                    db, factura.id, numero_factura, bodega_id,
                    linea["producto_id"], linea["cantidad"], usuario_id,
                )

        FacturaRepository.agregar_cambio(
            db, factura.id, usuario_id, f"Registrada por ${_miles(factura.monto_total)}"
        )
        db.commit()
        db.refresh(factura)

        return factura

    @staticmethod
    def _agregar_lote(db: Session, factura_id: int, linea: dict) -> FacturaDetalle:
        return FacturaRepository.agregar_detalle(
            db,
            FacturaDetalle(
                factura_id=factura_id,
                producto_id=linea["producto_id"],
                cantidad=linea["cantidad"],
                costo_unitario=linea["costo_unitario"],
                subtotal=linea["subtotal"],
                cantidad_disponible=linea["cantidad"],  # el lote nace completo
            ),
        )

    @staticmethod
    def modificar_factura(
        db: Session,
        factura_id: int,
        proveedor_id: int,
        numero_factura: str,
        rut_empresa: str,
        fecha_emision: date,
        detalles: list[dict],  # como en crear; "detalle_id" si la línea ya existía
        usuario_id: int,
        fecha_vencimiento: date | None = None,
        porcentaje_iva: float = 19.0,
        total_impreso: int | None = None,
        estado: str | None = None,
        ultimo_cambio: int | None = None,
    ) -> FacturaCompra:
        """
        Corrige una factura mal ingresada, aunque ya esté pagada.

        - Al inventario va solo la diferencia, con su movimiento.
        - No se puede dejar un lote en menos de lo que ya se vendió de él.
        - Si alguien ya había arreglado el stock con un ajuste, ese conteo manda:
          bajar la cantidad de la factura no lo descuenta de nuevo.
        - Si cambia un costo, las ventas que salieron de ese lote quedan con el
          costo correcto, así la ganancia no arrastra el error.
        """
        factura = FacturaRepository.obtener_por_id(db, factura_id, bloquear=True)
        if factura is None:
            raise ValueError("Factura no encontrada.")
        if factura.estado == "anulada":
            raise ValueError("Una factura anulada no se corrige. Ingrésala de nuevo.")
        if ultimo_cambio is not None and ultimo_cambio != FacturaRepository.ultimo_cambio(
            db, factura_id
        ):
            raise ValueError(
                "Otra persona cambió esta factura mientras la corregías. "
                "Ábrela de nuevo para ver cómo quedó."
            )
        estado = estado or factura.estado
        if estado not in (factura.estado, "pendiente", "pagada"):
            raise ValueError("El estado debe ser pendiente o pagada.")

        actuales = {d.id: d for d in FacturaRepository.listar_detalles(db, factura_id)}
        numero_factura = FacturaService._revisar_encabezado(
            db, proveedor_id, numero_factura, rut_empresa, fecha_emision,
            fecha_vencimiento, factura,
        )
        lineas = FacturaService._revisar_lineas(
            db, detalles, {d.producto_id for d in actuales.values()}
        )
        montos = FacturaService._calcular_montos(lineas, porcentaje_iva, total_impreso)

        nuevas = {}
        for linea in lineas:
            detalle_id = linea["detalle_id"]
            if detalle_id is None:
                continue
            detalle = actuales.get(detalle_id)
            if (
                detalle is None
                or detalle_id in nuevas
                or detalle.producto_id != linea["producto_id"]
            ):
                raise ValueError("Una línea ya no corresponde a esta factura. Ábrela de nuevo.")
            nuevas[detalle_id] = linea

        productos = ProductoRepository.bloquear(
            db,
            [d.producto_id for d in actuales.values()]
            + [linea["producto_id"] for linea in lineas],
        )
        for producto in productos.values():
            LoteService.ajustar_al_stock(db, producto.id, producto.stock)

        cambios = FacturaService._cambios_de_encabezado(
            db, factura, proveedor_id, numero_factura, rut_empresa,
            fecha_emision, fecha_vencimiento, estado,
        )
        diferencias: dict[int, int] = {}
        vendidas_por_linea = FacturaRepository.unidades_vendidas(db, list(actuales))

        for detalle in actuales.values():
            db.refresh(detalle)
            nombre = productos[detalle.producto_id].nombre
            linea = nuevas.get(detalle.id)
            cantidad = linea["cantidad"] if linea else 0
            salieron = detalle.cantidad - detalle.cantidad_disponible
            vendidas = vendidas_por_linea.get(detalle.id, 0)
            if cantidad < vendidas:
                raise ValueError(
                    f"De {nombre} ya se vendieron {vendidas} unidades de esta compra: "
                    f"la cantidad no puede quedar en {cantidad}. "
                    "Si la venta fue un error, anúlala primero."
                )

            partes = []
            if linea is None:
                partes.append("se quitó")
            elif cantidad != detalle.cantidad:
                partes.append(f"cantidad de {detalle.cantidad} a {cantidad}")
            if linea and linea["costo_unitario"] != detalle.costo_unitario:
                partes.append(
                    f"costo de ${_miles(detalle.costo_unitario)} "
                    f"a ${_miles(linea['costo_unitario'])}"
                )
                detalle.costo_unitario = linea["costo_unitario"]
                FacturaRepository.corregir_costo_de_ventas(
                    db, detalle.id, detalle.costo_unitario
                )

            disponible = detalle.cantidad_disponible
            if cantidad == 0:
                queda, diferencia = 0, -disponible
            elif cantidad >= salieron:
                queda, diferencia = cantidad - salieron, cantidad - detalle.cantidad
            else:
                queda, diferencia = min(disponible, cantidad - vendidas), 0
                partes.append("el stock no cambia, ya se había ajustado en Inventario")
            if partes:
                cambios.append(f"{nombre}: {', '.join(partes)}")

            diferencias[detalle.producto_id] = (
                diferencias.get(detalle.producto_id, 0) + diferencia
            )
            detalle.cantidad = cantidad
            detalle.cantidad_disponible = queda
            detalle.subtotal = cantidad * detalle.costo_unitario

        for linea in lineas:
            if linea["detalle_id"] is None:
                producto_id = linea["producto_id"]
                FacturaService._agregar_lote(db, factura_id, linea)
                diferencias[producto_id] = (
                    diferencias.get(producto_id, 0) + linea["cantidad"]
                )
                cambios.append(
                    f"{productos[producto_id].nombre}: se agregó, {linea['cantidad']} "
                    f"a ${_miles(linea['costo_unitario'])}"
                )

        if montos["monto_total"] != factura.monto_total:
            cambios.append(
                f"Total de ${_miles(factura.monto_total)} a ${_miles(montos['monto_total'])}"
            )
        elif montos["iva"] != factura.iva or montos["ajuste"] != factura.ajuste:
            cambios.append("IVA o ajuste corregido")
        if not cambios:
            raise ValueError("No hay cambios que guardar.")

        bodega_id = BodegaRepository.bodega_de_factura(db, factura_id)
        for producto_id, diferencia in sorted(diferencias.items()):
            FacturaService._mover_diferencia(
                db, factura, bodega_id, producto_id, diferencia, usuario_id,
                f"Corrección factura Nº{numero_factura}",
            )

        factura.proveedor_id = proveedor_id
        factura.numero_factura = numero_factura
        factura.rut_empresa = rut_empresa
        factura.fecha_emision = fecha_emision
        factura.fecha_vencimiento = fecha_vencimiento
        factura.estado = estado
        for campo, monto in montos.items():
            setattr(factura, campo, monto)
        FacturaService._guardar_encabezado(db, factura)

        FacturaRepository.agregar_cambio(
            db, factura_id, usuario_id, "Corregida. " + ". ".join(cambios)
        )
        db.commit()
        db.refresh(factura)
        return factura

    @staticmethod
    def _cambios_de_encabezado(
        db, factura, proveedor_id, numero, rut_empresa, emision, vencimiento, estado
    ) -> list[str]:
        cambios = []
        if proveedor_id != factura.proveedor_id:
            antes = ProveedorRepository.obtener_por_id(db, factura.proveedor_id)
            ahora = ProveedorRepository.obtener_por_id(db, proveedor_id)
            cambios.append(f"Proveedor de {antes.nombre} a {ahora.nombre}")
        if numero != factura.numero_factura:
            cambios.append(f"Número de {factura.numero_factura} a {numero}")
        if rut_empresa != factura.rut_empresa:
            cambios.append(f"RUT de tu empresa de {factura.rut_empresa} a {rut_empresa}")
        if emision != factura.fecha_emision:
            cambios.append(f"Emisión de {factura.fecha_emision:%d/%m/%Y} a {emision:%d/%m/%Y}")
        if vencimiento != factura.fecha_vencimiento:
            cambios.append(
                f"Vencimiento a {vencimiento:%d/%m/%Y}" if vencimiento else "Sin vencimiento"
            )
        if estado != factura.estado:
            cambios.append(f"Estado de {factura.estado} a {estado}")
        return cambios

    @staticmethod
    def _mover_diferencia(
        db: Session, factura: FacturaCompra, bodega_id: int | None,
        producto_id: int, diferencia: int, usuario_id: int, motivo: str,
    ) -> None:
        """
        Lleva al inventario una diferencia de esta compra, y a la bodega donde
        se guardó. Los lotes ya deben estar al día. Al sacar, primero la bodega:
        si no, la salida se cargaría a otra.
        """
        if diferencia == 0:
            return

        def en_bodega():
            if bodega_id is not None:
                BodegaService._mover_por_factura(
                    db, factura.id, factura.numero_factura, bodega_id,
                    producto_id, diferencia, usuario_id,
                )

        if diferencia < 0:
            en_bodega()
        InventarioService._aplicar_movimiento(
            db,
            producto_id=producto_id,
            tipo="entrada" if diferencia > 0 else "salida",
            cantidad=abs(diferencia),
            usuario_id=usuario_id,
            motivo=motivo,
        )
        if diferencia > 0:
            en_bodega()

    @staticmethod
    def adjuntar_archivo(
        db: Session, factura_id: int, archivo_path: str, usuario_id: int
    ) -> FacturaCompra:
        """El archivo anterior no se borra: queda anotado en el historial."""
        factura = FacturaRepository.obtener_por_id(db, factura_id, bloquear=True)
        if factura is None:
            raise ValueError("Factura no encontrada.")
        texto = "Archivo adjuntado"
        if factura.archivo_path:
            texto = f"Archivo reemplazado (antes: {factura.archivo_path})"
        factura.archivo_path = archivo_path
        FacturaRepository.agregar_cambio(db, factura_id, usuario_id, texto)
        db.commit()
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
    def marcar_pagada(db: Session, factura_id: int, usuario_id: int) -> FacturaCompra:
        factura = FacturaRepository.obtener_por_id(db, factura_id, bloquear=True)
        if factura is None:
            raise ValueError("Factura no encontrada.")
        if factura.estado == "anulada":
            raise ValueError("No se puede marcar como pagada una factura anulada.")
        if factura.estado == "pagada":
            return factura

        FacturaRepository.cambiar_estado(db, factura, "pagada")
        FacturaRepository.agregar_cambio(db, factura_id, usuario_id, "Marcada como pagada")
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
                    f"{salieron} de {detalle.cantidad}). "
                    "Si está mal ingresada, usa Corregir."
                )

        bodega_id = BodegaRepository.bodega_de_factura(db, factura_id)
        for detalle in detalles:
            # El lote se vacía antes de bajar el stock, para no descontar
            # de los lotes de otras facturas.
            detalle.cantidad_disponible = 0
            FacturaService._mover_diferencia(
                db, factura, bodega_id, detalle.producto_id, -detalle.cantidad,
                usuario_id, f"Anulación factura Nº{factura.numero_factura}",
            )

        FacturaRepository.cambiar_estado(db, factura, "anulada")
        FacturaRepository.agregar_cambio(db, factura_id, usuario_id, "Anulada")

        db.commit()
        db.refresh(factura)
        return factura
