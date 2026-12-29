import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.core.dependencies import DatabaseSession, SoloAdministrador
from app.core.respuestas import volver
from app.services.usuario_service import ROLES, UsuarioService
from app.templates_config import templates


router = APIRouter(prefix="/usuarios", tags=["usuarios"])

logger = logging.getLogger(__name__)


@router.get("", response_class=HTMLResponse)
def mostrar_usuarios(
    request: Request, db: DatabaseSession, usuario_actual: SoloAdministrador
):
    return templates.TemplateResponse(
        request=request,
        name="usuarios/index.html",
        context={
            "usuario": usuario_actual,
            "usuarios": UsuarioService.listar(db),
            "roles": ROLES,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/crear")
def crear_usuario(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    nombre: str = Form(""),
    nombre_usuario: str = Form(""),
    password: str = Form(""),
    rol: str = Form(""),
):
    try:
        usuario = UsuarioService.crear(db, nombre, nombre_usuario, password, rol)
    except ValueError as error:
        return volver("/usuarios", error=str(error))

    logger.info("Usuario %s creado por %s", usuario.id, usuario_actual.id)
    return volver("/usuarios", mensaje=f"{usuario.nombre} ya puede entrar a Mabri.")


@router.post("/{usuario_id}/editar")
def editar_usuario(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    usuario_id: int,
    rol: str = Form(""),
    activo: bool = Form(False),
    password: str = Form(""),
):
    try:
        usuario = UsuarioService.modificar(db, usuario_id, rol, activo, password)
    except ValueError as error:
        db.rollback()
        return volver("/usuarios", error=str(error))

    logger.info("Usuario %s modificado por %s", usuario.id, usuario_actual.id)
    return volver("/usuarios", mensaje=f"Cambios guardados para {usuario.nombre}.")
