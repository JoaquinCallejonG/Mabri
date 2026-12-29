import json
import logging
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.factura_service import (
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
    return datetime.strptime(valor, "%Y-%m-%d").date()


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
        "archivo_nombre": factura.archivo_path,
        "cantidad_lineas": cantidad_lineas.get(factura.id, 0),
    }


def _construir_producto_dict(producto) -> dict:
    return {
        "id": producto.id,
        "nombre": producto.nombre,
        "codigo_barras": producto.codigo_barras,
        "stock": producto.stock,
        "costo_unitario": producto.costo_unitario,
    }


@router.get("", response_class=HTMLResponse)
def mostrar_facturas(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    facturas_orm = FacturaService.listar_todas(db)

    proveedores_orm = ProveedorRepository.listar_activos(db)
    proveedores_por_id = {p.id: p for p in proveedores_orm}

    cantidad_lineas = {
        factura.id: len(FacturaService.obtener_con_detalle(db, factura.id)[1])
        for factura in facturas_orm
    }

    facturas = [
        _construir_factura_dict(f, proveedores_por_id, cantidad_lineas) for f in facturas_orm
    ]

    productos_orm = ProductoService.listar_activos(db)
    productos = [_construir_producto_dict(p) for p in productos_orm]

    resumen = FacturaService.obtener_resumen(db)

    return templates.TemplateResponse(
        request=request,
        name="facturas/index.html",
        context={
            "usuario": {"nombre": usuario_actual.nombre},
            "facturas": facturas,
            "resumen": resumen,
            "limites": {
                "cantidad": MAX_CANTIDAD,
                "costo_unitario": MAX_COSTO_UNITARIO,
                "total": MAX_TOTAL,
            },
            "proveedores": proveedores_orm,
            "productos_json": json.dumps(productos),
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
):
    """Aviso mientras se llena el formulario. Quien impide es crear_factura."""
    try:
        factura = FacturaService.buscar_duplicada(db, proveedor_id, numero_factura)
    except ValueError:
        factura = None

    if factura is None:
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

    productos_orm = {p.id: p for p in ProductoService.listar_activos(db)}
    proveedor = ProveedorRepository.obtener_por_id(db, factura.proveedor_id)

    return {
        "id": factura.id,
        "proveedor": proveedor.nombre if proveedor else f"Proveedor #{factura.proveedor_id}",
        "numero_factura": factura.numero_factura,
        "estado": factura.estado,
        "monto_neto": factura.monto_neto,
        "iva": factura.iva,
        "monto_total": factura.monto_total,
        "lineas": [
            {
                "producto": (
                    productos_orm[d.producto_id].nombre
                    if d.producto_id in productos_orm
                    else f"Producto #{d.producto_id}"
                ),
                "cantidad": d.cantidad,
                "costo_unitario": d.costo_unitario,
                "subtotal": d.subtotal,
                "cantidad_disponible": d.cantidad_disponible,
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
    lineas_json: str = Form(...),  # [{"producto_id":1,"cantidad":2,"costo_unitario":1000}, ...]
):
    try:
        detalles = json.loads(lineas_json)

        FacturaService.crear_factura(
            db,
            proveedor_id=proveedor_id,
            numero_factura=numero_factura,
            rut_empresa=rut_empresa,
            fecha_emision=_parsear_fecha(fecha_emision),
            fecha_vencimiento=_parsear_fecha(fecha_vencimiento),
            porcentaje_iva=porcentaje_iva,
            detalles=detalles,
            usuario_id=usuario_actual.id,
        )
    except (ValueError, json.JSONDecodeError, TypeError) as error:
        logger.warning("No se pudo registrar la factura: %s", error)
        return RedirectResponse(
            url="/facturas?error=" + quote(f"No se pudo registrar la factura: {error}"),
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/facturas?mensaje=Factura registrada correctamente. El stock de sus líneas ya se sumó al inventario.",
        status_code=status.HTTP_303_SEE_OTHER,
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
        return RedirectResponse(
            url=f"/facturas?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/facturas?mensaje=Factura anulada. Se revirtió el stock que había ingresado.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{factura_id}/marcar-pagada")
def marcar_pagada(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    factura_id: int,
):
    try:
        FacturaService.marcar_pagada(db, factura_id)
    except ValueError as error:
        return RedirectResponse(
            url=f"/facturas?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/facturas?mensaje=Factura marcada como pagada.",
        status_code=status.HTTP_303_SEE_OTHER,
    )
