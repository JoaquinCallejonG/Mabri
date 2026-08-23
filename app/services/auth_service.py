from sqlalchemy.orm import Session

from app.core.security import verificar_password
from app.models.usuario import Usuario
from app.repositories.usuario_repository import UsuarioRepository


class AuthService:
    """
    Reglas de negocio de autenticación.
    """

    @staticmethod
    def autenticar(
        db: Session,
        identificador: str,
        password: str,
    ) -> Usuario | None:
        usuario = UsuarioRepository.buscar_por_identificador(
            db=db,
            identificador=identificador,
        )

        if usuario is None:
            return None

        if not usuario.activo:
            return None

        if not verificar_password(
            password=password,
            password_hash=usuario.password_hash,
        ):
            return None

        return usuario