import logging
import re

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.dependencies import DatabaseSession, SoloAdministrador
from app.core.respuestas import volver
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


def _volver_a(origen: str, **aviso: str) -> RedirectResponse:
    """Solo a pantallas de Mabri: `origen` llega desde el navegador."""
    if not re.fullmatch(r"/(facturas|proveedores(/[0-9]+)?)", origen):
        origen = "/proveedores"
    return volver(origen, **aviso)


def _resumir_facturas(facturas: list) -> dict:
    """Sumas de un grupo de facturas. Las anuladas se cuentan aparte."""
    vigentes = [f for f in facturas if f.estado != "anulada"]
    pendientes = [f for f in vigentes if f.estado != "pagada"]
    return {
        "cantidad_facturas": len(vigentes),
        "anuladas": len(facturas) - len(vigentes),
        "pendientes": len(pendientes),
        "por_pagar": sum(f.monto_total for f in pendientes),
        "pagadas": len(vigentes) - len(pendientes),
        "total_comprado": sum(f.monto_total for f in vigentes),
        "ultima_compra": (
            f"{max(f.fecha_emision for f in vigentes):%Y-%m-%d}" if vigentes else None
        ),
    }


@router.get("", response_class=HTMLResponse)
def mostrar_proveedores(
    request: Request,
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
):
    proveedores = [
        {
            "id": proveedor.id,
            "nombre": proveedor.nombre,
            "rut": proveedor.rut,
            "telefono": proveedor.telefono,
            "email": proveedor.email,
            "activo": proveedor.estado == "activo",
            "por_revisar": ProveedorService.por_revisar(proveedor),
            **_resumir_facturas(FacturaService.listar_por_proveedor(db, proveedor.id)),
        }
        for proveedor in ProveedorRepository.listar_todos(db)
    ]
    activos = [p for p in proveedores if p["activo"]]

    # Los totales incluyen a los desactivados: así coinciden con Facturas.
    resumen = {
        "cantidad_proveedores": len(activos),
        "por_revisar": sum(1 for p in activos if p["por_revisar"]),
        "por_pagar": sum(p["por_pagar"] for p in proveedores),
        "total_comprado": sum(p["total_comprado"] for p in proveedores),
    }

    return templates.TemplateResponse(
        request=request,
        name="proveedores/index.html",
        context={
            "usuario": usuario_actual,
            "proveedores": activos,
            "desactivados": [p for p in proveedores if not p["activo"]],
            "resumen": resumen,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.get("/revisar")
def revisar_proveedor(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    rut: str = "",
    nombre: str = "",
    telefono: str = "",
    email: str = "",
    direccion: str = "",
    proveedor_id: int | None = None,
):
    """Revisa el formulario antes de guardar. No guarda nada."""
    proveedor = (
        ProveedorRepository.obtener_por_id(db, proveedor_id) if proveedor_id else None
    )
    return ProveedorService.revisar_datos(
        db,
        {
            "rut": rut,
            "nombre": nombre,
            "telefono": telefono,
            "email": email,
            "direccion": direccion,
        },
        proveedor,
    )


@router.get("/{proveedor_id}", response_class=HTMLResponse)
def mostrar_detalle_proveedor(
    request: Request,
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    proveedor_id: int,
):
    proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
    if proveedor is None:
        return volver("/proveedores", error="Proveedor no encontrado.")

    facturas = FacturaService.listar_por_proveedor(db, proveedor_id)

    return templates.TemplateResponse(
        request=request,
        name="proveedores/detalle.html",
        context={
            "usuario": usuario_actual,
            "proveedor": proveedor,
            "por_revisar": ProveedorService.por_revisar(proveedor),
            "facturas": [_construir_factura_resumen(f) for f in facturas],
            "resumen": _resumir_facturas(facturas),
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/crear")
def crear_proveedor(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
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
        return _volver_a(origen, error=str(error))

    return _volver_a(origen, mensaje="Proveedor creado correctamente.")


@router.post("/{proveedor_id}/editar")
def editar_proveedor(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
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
        return _volver_a(origen, error=str(error))

    return _volver_a(origen, mensaje="Proveedor actualizado correctamente.")


@router.post("/{proveedor_id}/eliminar")
def eliminar_proveedor(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    proveedor_id: int,
    origen: str = Form("/facturas"),
):
    try:
        ProveedorService.desactivar_proveedor(db, proveedor_id)
    except ValueError as error:
        return _volver_a(origen, error=str(error))

    return _volver_a(origen, mensaje="Proveedor desactivado.")


@router.post("/{proveedor_id}/reactivar")
def reactivar_proveedor(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    proveedor_id: int,
):
    try:
        proveedor = ProveedorService.reactivar_proveedor(db, proveedor_id)
    except ValueError as error:
        return volver("/proveedores", error=str(error))

    return volver("/proveedores", mensaje=f"{proveedor.nombre} está activo de nuevo.")
