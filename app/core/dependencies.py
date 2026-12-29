from typing import Annotated
from urllib.parse import urlencode

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.usuario import Usuario
from app.repositories.usuario_repository import UsuarioRepository


DatabaseSession = Annotated[Session, Depends(get_db)]


def obtener_usuario_actual(
    request: Request,
    db: DatabaseSession,
) -> Usuario:
    usuario_id = request.session.get("usuario_id")

    if usuario_id is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/auth/login"},
        )

    usuario = UsuarioRepository.buscar_por_id(
        db=db,
        usuario_id=int(usuario_id),
    )

    if usuario is None or not usuario.activo:
        request.session.clear()

        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/auth/login"},
        )

    return usuario


UsuarioActual = Annotated[
    Usuario,
    Depends(obtener_usuario_actual),
]


def exigir_administrador(usuario: UsuarioActual) -> Usuario:
    if usuario.rol != "administrador":
        aviso = urlencode({"error": "Eso solo lo puede hacer un administrador."})
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": f"/dashboard?{aviso}"},
        )

    return usuario


SoloAdministrador = Annotated[
    Usuario,
    Depends(exigir_administrador),
]
