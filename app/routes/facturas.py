import json
import logging
import re
from datetime import datetime

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.core.fechas import ZONA
from app.core.respuestas import volver
from app.repositories.factura_repository import FacturaRepository
from app.repositories.producto_repository import ProductoRepository
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.archivo_service import MAX_BYTES, ArchivoService
from app.services.bodega_service import BodegaService
from app.services.caja_service import pesos
from app.services.factura_service import (
    CAMBIO_DE_COSTO_RARO,
    MAX_AJUSTE_PORCENTAJE,
    MAX_CANTIDAD,
    MAX_COSTO_UNITARIO,
    MAX_TOTAL,
    FacturaService,
)
from app.services.producto_service import ProductoService
from app.templates_config import templates


router = APIRouter(prefix="/facturas", tags=["facturas"])

logger = logging.getLogger(__name__)


def _parsear_fecha(valor: str | None):
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"La fecha {valor[:20]} no existe.")


def _parsear_pesos(valor: str | None) -> int | None:
    """"12.500" o "$12500" valen 12500; vacío es None."""
    texto = (valor or "").replace("$", "").replace(" ", "")
    if not texto:
        return None
    if not re.fullmatch(r"\d{1,9}|\d{1,3}(\.\d{3})+", texto):
        raise ValueError("El total impreso debe ser un número entero de pesos.")
    return int(texto.replace(".", ""))


def _leer_archivos(archivos: list[UploadFile] | None) -> str | None:
    """Comprime y guarda lo que se subió. Devuelve su ruta, o None si nada."""
    contenido = ArchivoService.preparar(
        [archivo.file.read(MAX_BYTES + 1) for archivo in archivos or []]
    )
    return ArchivoService.guardar(contenido) if contenido else None


def _construir_factura_dict(factura, proveedores_por_id: dict, cantidad_lineas: dict) -> dict:
    proveedor = proveedores_por_id.get(factura.proveedor_id)

    return {
        "id": factura.id,
        "proveedor": proveedor.nombre if proveedor else f"Proveedor #{factura.proveedor_id}",
        "rut_proveedor": proveedor.rut if proveedor else "",
        "numero_factura": factura.numero_factura,
        "fecha_emision": factura.fecha_emision.strftime("%Y-%m-%d"),
        "fecha_vencimiento": (
            factura.fecha_vencimiento.strftime("%Y-%m-%d")
            if factura.fecha_vencimiento
            else ""
        ),
        "monto_neto": factura.monto_neto,
        "iva": factura.iva,
        "monto_total": factura.monto_total,
        "estado": factura.estado,
        "tiene_archivo": bool(factura.archivo_path),
        "cantidad_lineas": cantidad_lineas.get(factura.id, 0),
    }


def _construir_producto_dict(producto, ultimos_costos: dict[int, int]) -> dict:
    return {
        "id": producto.id,
        "nombre": producto.nombre,
        "codigo_barras": producto.codigo_barras,
        "stock": producto.stock,
        "costo_unitario": producto.costo_unitario,
        "ultimo_costo": ultimos_costos.get(producto.id, producto.costo_unitario),
    }


@router.get("", response_class=HTMLResponse)
def mostrar_facturas(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    facturas_orm = FacturaService.listar_todas(db)

    # Los desactivados conservan su nombre en las facturas, pero no se
    # ofrecen al registrar una nueva.
    proveedores_por_id = {p.id: p for p in ProveedorRepository.listar_todos(db)}
    proveedores_orm = [
        p for p in proveedores_por_id.values() if p.estado == "activo"
    ]

    cantidad_lineas = FacturaRepository.contar_lineas(db)

    facturas = [
        _construir_factura_dict(f, proveedores_por_id, cantidad_lineas) for f in facturas_orm
    ]

    productos_orm = ProductoService.listar_activos(db)
    ultimos_costos = FacturaRepository.ultimo_costo(db)
    productos = [_construir_producto_dict(p, ultimos_costos) for p in productos_orm]

    resumen = FacturaService.obtener_resumen(db)

    return templates.TemplateResponse(
        request=request,
        name="facturas/index.html",
        context={
            "usuario": usuario_actual,
            "facturas": facturas,
            "resumen": resumen,
            "limites": {
                "cantidad": MAX_CANTIDAD,
                "costo_unitario": MAX_COSTO_UNITARIO,
                "total": MAX_TOTAL,
                "ajuste": MAX_AJUSTE_PORCENTAJE,
                "cambio_costo": CAMBIO_DE_COSTO_RARO,
                "archivo": MAX_BYTES,
            },
            "proveedores": proveedores_orm,
            "bodegas": BodegaService.listar_activas(db),
            # "<" escapado: un nombre no puede cerrar la etiqueta <script>.
            "productos_json": json.dumps(productos).replace("<", "\\u003c"),
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.get("/duplicada")
def consultar_duplicada(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    proveedor_id: int,
    numero_factura: str,
    factura_id: int | None = None,
):
    """Aviso mientras se llena el formulario. Quien impide es FacturaService.
    `factura_id` es la que se está corrigiendo: no se compara consigo misma."""
    try:
        factura = FacturaService.buscar_duplicada(db, proveedor_id, numero_factura)
    except ValueError:
        factura = None

    if factura is None or factura.id == factura_id:
        return {"duplicada": False}
    return {"duplicada": True, "mensaje": FacturaService.mensaje_duplicada(factura)}


@router.get("/{factura_id}/detalle")
def obtener_detalle_factura(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    factura_id: int,
):
    """
    Endpoint JSON liviano para el modal de detalle (evita recargar
    toda la página solo para ver las líneas de una factura).
    """
    factura, detalles = FacturaService.obtener_con_detalle(db, factura_id)

    if factura is None:
        return JSONResponse(status_code=404, content={"error": "Factura no encontrada."})

    productos_orm = ProductoRepository.por_ids(db, [d.producto_id for d in detalles])
    proveedor = ProveedorRepository.obtener_por_id(db, factura.proveedor_id)
    vendidas = FacturaRepository.unidades_vendidas(db, [d.id for d in detalles])

    return {
        "id": factura.id,
        "proveedor": proveedor.nombre if proveedor else f"Proveedor #{factura.proveedor_id}",
        "numero_factura": factura.numero_factura,
        "estado": factura.estado,
        "monto_neto": factura.monto_neto,
        "iva": factura.iva,
        "ajuste": factura.ajuste,
        "monto_total": factura.monto_total,
        "tiene_archivo": bool(factura.archivo_path),
        # Lo que necesita el formulario para corregirla.
        "proveedor_id": factura.proveedor_id,
        "rut_empresa": factura.rut_empresa,
        "fecha_emision": factura.fecha_emision.isoformat(),
        "fecha_vencimiento": (
            factura.fecha_vencimiento.isoformat() if factura.fecha_vencimiento else ""
        ),
        "porcentaje_iva": FacturaService.porcentaje_iva(factura),
        "ultimo_cambio": FacturaRepository.ultimo_cambio(db, factura_id),
        "cambios": [
            {
                "fecha": cambio.created_at.astimezone(ZONA).strftime("%d/%m/%Y %H:%M"),
                "usuario": nombre,
                "detalle": cambio.detalle,
            }
            for cambio, nombre in FacturaRepository.listar_cambios(db, factura_id)
        ],
        "lineas": [
            {
                "detalle_id": d.id,
                "producto_id": d.producto_id,
                "producto": (
                    productos_orm[d.producto_id].nombre
                    if d.producto_id in productos_orm
                    else f"Producto #{d.producto_id}"
                ),
                "cantidad": d.cantidad,
                "costo_unitario": d.costo_unitario,
                "subtotal": d.subtotal,
                "cantidad_disponible": d.cantidad_disponible,
                "vendidas": vendidas.get(d.id, 0),
            }
            for d in detalles
        ],
    }


@router.post("/crear")
def crear_factura(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    proveedor_id: int = Form(...),
    numero_factura: str = Form(...),
    rut_empresa: str = Form(...),
    fecha_emision: str = Form(...),
    fecha_vencimiento: str | None = Form(None),
    porcentaje_iva: float = Form(19.0),
    total_impreso: str = Form(""),
    bodega_id: str = Form(""),
    lineas_json: str = Form(...),  # [{"producto_id":1,"cantidad":2,"costo_unitario":1000}, ...]
    archivos: list[UploadFile] | None = File(None),
):
    archivo_path = None
    try:
        archivo_path = _leer_archivos(archivos)
        FacturaService.crear_factura(
            db,
            proveedor_id=proveedor_id,
            numero_factura=numero_factura,
            rut_empresa=rut_empresa,
            fecha_emision=_parsear_fecha(fecha_emision),
            fecha_vencimiento=_parsear_fecha(fecha_vencimiento),
            porcentaje_iva=porcentaje_iva,
            total_impreso=_parsear_pesos(total_impreso),
            bodega_id=int(bodega_id) if bodega_id else None,
            detalles=json.loads(lineas_json),
            usuario_id=usuario_actual.id,
            archivo_path=archivo_path,
        )
    except (ValueError, TypeError) as error:
        db.rollback()
        ArchivoService.descartar(archivo_path)
        logger.warning("No se pudo registrar la factura: %s", error)
        return volver("/facturas", error=f"No se pudo registrar la factura: {error}")
    except Exception:
        ArchivoService.descartar(archivo_path)
        raise

    return volver(
        "/facturas",
        mensaje="Factura registrada correctamente. El stock de sus líneas ya se sumó al inventario.",
    )


@router.post("/{factura_id}/modificar")
def modificar_factura(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    factura_id: int,
    proveedor_id: int = Form(...),
    numero_factura: str = Form(...),
    rut_empresa: str = Form(...),
    fecha_emision: str = Form(...),
    fecha_vencimiento: str | None = Form(None),
    porcentaje_iva: float = Form(19.0),
    total_impreso: str = Form(""),
    estado: str = Form(""),
    ultimo_cambio: int = Form(...),
    lineas_json: str = Form(...),  # como en crear, con "detalle_id" en las que ya estaban
):
    try:
        factura = FacturaService.modificar_factura(
            db,
            factura_id,
            proveedor_id=proveedor_id,
            numero_factura=numero_factura,
            rut_empresa=rut_empresa,
            fecha_emision=_parsear_fecha(fecha_emision),
            fecha_vencimiento=_parsear_fecha(fecha_vencimiento),
            porcentaje_iva=porcentaje_iva,
            total_impreso=_parsear_pesos(total_impreso),
            estado=estado or None,
            ultimo_cambio=ultimo_cambio,
            detalles=json.loads(lineas_json),
            usuario_id=usuario_actual.id,
        )
    except (ValueError, TypeError) as error:
        db.rollback()
        return volver("/facturas", error=f"No se corrigió la factura: {error}")

    mensaje = (
        f"Factura Nº{factura.numero_factura} corregida: total {pesos(factura.monto_total)}. "
        "El inventario ya quedó al día."
    )
    if factura.estado == "pagada":
        mensaje += " Si por esto pagaste o te devolvieron efectivo, regístralo en Caja."
    return volver("/facturas", mensaje=mensaje)


@router.post("/{factura_id}/archivo")
def adjuntar_archivo(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    factura_id: int,
    archivos: list[UploadFile] = File(...),
):
    archivo_path = None
    try:
        archivo_path = _leer_archivos(archivos)
        if archivo_path is None:
            raise ValueError("Elige un PDF o una foto.")
        FacturaService.adjuntar_archivo(db, factura_id, archivo_path, usuario_actual.id)
    except ValueError as error:
        db.rollback()
        ArchivoService.descartar(archivo_path)
        return volver("/facturas", error=str(error))
    except Exception:
        ArchivoService.descartar(archivo_path)
        raise
    return volver("/facturas", mensaje="Documento guardado. Ábrelo con Ver documento.")


@router.get("/{factura_id}/archivo")
def ver_archivo(db: DatabaseSession, usuario_actual: UsuarioActual, factura_id: int):
    factura, _ = FacturaService.obtener_con_detalle(db, factura_id)
    ruta = ArchivoService.ubicar(factura.archivo_path) if factura else None
    if ruta is None:
        return volver("/facturas", error="No se encontró el documento de esa factura.")
    return FileResponse(
        ruta,
        media_type="application/pdf",
        filename=f"factura-{factura.numero_factura}.pdf",
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.post("/{factura_id}/anular")
def anular_factura(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    factura_id: int,
):
    try:
        FacturaService.anular_factura(db, factura_id, usuario_actual.id)
    except ValueError as error:
        return volver("/facturas", error=str(error))

    return volver(
        "/facturas",
        mensaje="Factura anulada. Se revirtió el stock que había ingresado.",
    )


@router.post("/{factura_id}/marcar-pagada")
def marcar_pagada(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    factura_id: int,
):
    try:
        FacturaService.marcar_pagada(db, factura_id, usuario_actual.id)
    except ValueError as error:
        return volver("/facturas", error=str(error))

    return volver(
        "/facturas",
        mensaje="Factura marcada como pagada. Si la pagaste con efectivo de la "
        "caja, registra también el retiro en Caja.",
    )
