from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.core.dependencies import DatabaseSession, SoloAdministrador, UsuarioActual
from app.core.respuestas import volver
from app.services.cliente_service import ClienteService
from app.templates_config import templates


router = APIRouter(prefix="/clientes", tags=["clientes"])


@router.get("", response_class=HTMLResponse)
def mostrar_clientes(
    request: Request, db: DatabaseSession, usuario_actual: UsuarioActual
):
    clientes = ClienteService.listar_con_compras(db)

    return templates.TemplateResponse(
        request=request,
        name="clientes/index.html",
        context={
            "usuario": usuario_actual,
            "clientes": clientes,
            "resumen": {
                "activos": sum(1 for c in clientes if c["cliente"].activo),
                "compras": sum(c["compras"] for c in clientes),
                "total": sum(c["total"] for c in clientes),
            },
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.get("/{cliente_id}", response_class=HTMLResponse)
def mostrar_cliente(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    cliente_id: int,
):
    try:
        ficha = ClienteService.obtener_ficha(db, cliente_id)
    except ValueError as error:
        return volver("/clientes", error=str(error))

    return templates.TemplateResponse(
        request=request,
        name="clientes/detalle.html",
        context={
            "usuario": usuario_actual,
            **ficha,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/crear")
def crear_cliente(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    nombre: str = Form(""),
    rut: str = Form(""),
    telefono: str = Form(""),
    email: str = Form(""),
    notas: str = Form(""),
):
    try:
        cliente = ClienteService.guardar(db, nombre, rut, telefono, email, notas)
    except ValueError as error:
        return volver("/clientes", error=str(error))

    return volver("/clientes", mensaje=f"{cliente.nombre} quedó registrado.")


@router.post("/{cliente_id}/editar")
def editar_cliente(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    cliente_id: int,
    nombre: str = Form(""),
    rut: str = Form(""),
    telefono: str = Form(""),
    email: str = Form(""),
    notas: str = Form(""),
):
    try:
        ClienteService.guardar(db, nombre, rut, telefono, email, notas, cliente_id)
    except ValueError as error:
        return volver(f"/clientes/{cliente_id}", error=str(error))

    return volver(f"/clientes/{cliente_id}", mensaje="Datos guardados.")


@router.post("/{cliente_id}/desactivar")
def desactivar_cliente(
    db: DatabaseSession, usuario_actual: SoloAdministrador, cliente_id: int
):
    return _cambiar_estado(db, cliente_id, activo=False)


@router.post("/{cliente_id}/reactivar")
def reactivar_cliente(
    db: DatabaseSession, usuario_actual: SoloAdministrador, cliente_id: int
):
    return _cambiar_estado(db, cliente_id, activo=True)


def _cambiar_estado(db, cliente_id: int, activo: bool):
    try:
        cliente = ClienteService.cambiar_estado(db, cliente_id, activo)
    except ValueError as error:
        return volver("/clientes", error=str(error))

    estado = "activo de nuevo" if activo else "desactivado. Sus compras se conservan"
    return volver("/clientes", mensaje=f"{cliente.nombre} quedó {estado}.")
