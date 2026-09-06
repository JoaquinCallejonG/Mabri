import logging

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.factura_service import FacturaService
from app.services.proveedor_service import ProveedorService
from app.templates_config import templates


router = APIRouter(prefix="/proveedores", tags=["proveedores"])

logger = logging.getLogger(__name__)


# Además del modal "Proveedores" dentro de /facturas (que sigue
# funcionando igual que antes), este módulo ahora tiene sus propias
# dos vistas:
#
#   GET  /proveedores            -> listado con totales por proveedor
#   GET  /proveedores/{id}       -> detalle: datos + historial de
#                                    facturas de ese proveedor
#
# Los POST de crear/editar/eliminar son los mismos de siempre; se les
# agregó un campo opcional `origen` (a dónde volver después) para que
# tanto el modal de /facturas como estas páginas nuevas puedan usarlos
# sin pisarse. Si no se manda `origen`, el comportamiento es idéntico
# al de antes (vuelve a /facturas).


def _construir_factura_resumen(factura) -> dict:
    return {
        "id": factura.id,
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
    }


@router.get("", response_class=HTMLResponse)
def mostrar_proveedores(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    proveedores_orm = ProveedorRepository.listar_activos(db)

    proveedores = []
    total_general = 0

    for proveedor in proveedores_orm:
        facturas_proveedor = FacturaService.listar_por_proveedor(db, proveedor.id)
        vigentes = [f for f in facturas_proveedor if f.estado != "anulada"]
        total_comprado = sum(f.monto_total for f in vigentes)
        total_general += total_comprado

        ultima_compra = None
        if facturas_proveedor:
            ultima_compra = max(f.fecha_emision for f in facturas_proveedor)

        proveedores.append(
            {
                "id": proveedor.id,
                "nombre": proveedor.nombre,
                "rut": proveedor.rut,
                "telefono": proveedor.telefono,
                "email": proveedor.email,
                "direccion": proveedor.direccion,
                "cantidad_facturas": len(facturas_proveedor),
                "total_comprado": total_comprado,
                "ultima_compra": (
                    ultima_compra.strftime("%Y-%m-%d") if ultima_compra else None
                ),
            }
        )

    resumen = {
        "cantidad_proveedores": len(proveedores),
        "con_compras": sum(1 for p in proveedores if p["cantidad_facturas"] > 0),
        "total_comprado": total_general,
    }

    return templates.TemplateResponse(
        request=request,
        name="proveedores/index.html",
        context={
            "usuario": {"nombre": usuario_actual.nombre},
            "proveedores": proveedores,
            "resumen": resumen,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.get("/{proveedor_id}", response_class=HTMLResponse)
def mostrar_detalle_proveedor(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    proveedor_id: int,
):
    proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
    if proveedor is None:
        return RedirectResponse(
            url="/proveedores?error=Proveedor no encontrado.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    facturas_orm = FacturaService.listar_por_proveedor(db, proveedor_id)
    facturas = [_construir_factura_resumen(f) for f in facturas_orm]

    vigentes = [f for f in facturas if f["estado"] != "anulada"]

    resumen = {
        "cantidad_facturas": len(facturas),
        "total_comprado": sum(f["monto_total"] for f in vigentes),
        "pendientes": sum(1 for f in facturas if f["estado"] == "pendiente"),
        "pagadas": sum(1 for f in facturas if f["estado"] == "pagada"),
        "anuladas": sum(1 for f in facturas if f["estado"] == "anulada"),
    }

    return templates.TemplateResponse(
        request=request,
        name="proveedores/detalle.html",
        context={
            "usuario": {"nombre": usuario_actual.nombre},
            "proveedor": proveedor,
            "facturas": facturas,
            "resumen": resumen,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/crear")
def crear_proveedor(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    rut: str = Form(...),
    nombre: str = Form(...),
    codigo_interno: str = Form(""),
    direccion: str = Form(""),
    email: str = Form(""),
    telefono: str = Form(""),
    descripcion: str = Form(""),
    origen: str = Form("/facturas"),
):
    try:
        ProveedorService.crear_proveedor(
            db,
            rut=rut,
            nombre=nombre,
            codigo_interno=codigo_interno or None,
            direccion=direccion or None,
            email=email or None,
            telefono=telefono or None,
            descripcion=descripcion or None,
        )
    except ValueError as error:
        logger.warning("No se pudo crear el proveedor: %s", error)
        return RedirectResponse(
            url=f"{origen}?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"{origen}?mensaje=Proveedor creado correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{proveedor_id}/editar")
def editar_proveedor(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    proveedor_id: int,
    rut: str = Form(...),
    nombre: str = Form(...),
    codigo_interno: str = Form(""),
    direccion: str = Form(""),
    email: str = Form(""),
    telefono: str = Form(""),
    descripcion: str = Form(""),
    origen: str = Form("/facturas"),
):
    try:
        ProveedorService.modificar_proveedor(
            db,
            proveedor_id,
            rut=rut,
            nombre=nombre,
            codigo_interno=codigo_interno or None,
            direccion=direccion or None,
            email=email or None,
            telefono=telefono or None,
            descripcion=descripcion or None,
        )
    except ValueError as error:
        return RedirectResponse(
            url=f"{origen}?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"{origen}?mensaje=Proveedor actualizado correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{proveedor_id}/eliminar")
def eliminar_proveedor(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    proveedor_id: int,
    origen: str = Form("/facturas"),
):
    try:
        ProveedorService.desactivar_proveedor(db, proveedor_id)
    except ValueError as error:
        return RedirectResponse(
            url=f"{origen}?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=f"{origen}?mensaje=Proveedor desactivado.",
        status_code=status.HTTP_303_SEE_OTHER,
    )
