import logging

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.dependencies import DatabaseSession
from app.services.auth_service import AuthService
from app.templates_config import templates


router = APIRouter(
    prefix="/auth",
    tags=["Autenticación"],
)

logger = logging.getLogger(__name__)


@router.get("/login")
def mostrar_login(
    request: Request,
):
    if request.session.get("usuario_id") is not None:
        return RedirectResponse(
            url="/dashboard",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={
            "error": None,
        },
    )


@router.post("/login")
def procesar_login(
    request: Request,
    db: DatabaseSession,
    identificador: str = Form(...),
    password: str = Form(...),
):
    usuario = AuthService.autenticar(
        db=db,
        identificador=identificador,
        password=password,
    )

    if usuario is None:
        logger.warning(
            "Intento de inicio de sesión rechazado para: %s",
            identificador,
        )

        return templates.TemplateResponse(
            request=request,
            name="auth/login.html",
            context={
                "error": (
                    "El usuario o la contraseña no son correctos."
                ),
                "identificador": identificador,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    request.session.clear()
    request.session["usuario_id"] = usuario.id

    logger.info(
        "Inicio de sesión correcto. usuario_id=%s",
        usuario.id,
    )

    return RedirectResponse(
        url="/dashboard",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/logout")
def cerrar_sesion(
    request: Request,
):
    usuario_id = request.session.get("usuario_id")

    request.session.clear()

    logger.info(
        "Cierre de sesión. usuario_id=%s",
        usuario_id,
    )

    return RedirectResponse(
        url="/auth/login",
        status_code=status.HTTP_303_SEE_OTHER,
    )