from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.usuario import Usuario


class UsuarioRepository:
    """
    Acceso a datos relacionado con usuarios.
    """

    @staticmethod
    def buscar_por_id(
        db: Session,
        usuario_id: int,
    ) -> Usuario | None:
        sentencia = select(Usuario).where(
            Usuario.id == usuario_id
        )

        return db.scalar(sentencia)

    @staticmethod
    def buscar_por_identificador(
        db: Session,
        identificador: str,
    ) -> Usuario | None:
        """
        Permite iniciar sesión con nombre de usuario o correo.
        """

        identificador_normalizado = identificador.strip().lower()

        sentencia = select(Usuario).where(
            or_(
                Usuario.nombre_usuario
                == identificador_normalizado,
                Usuario.correo == identificador_normalizado,
            )
        )

        return db.scalar(sentencia)

    @staticmethod
    def buscar_por_nombre_usuario(
        db: Session,
        nombre_usuario: str,
    ) -> Usuario | None:
        sentencia = select(Usuario).where(
            Usuario.nombre_usuario
            == nombre_usuario.strip().lower()
        )

        return db.scalar(sentencia)

    @staticmethod
    def crear(
        db: Session,
        usuario: Usuario,
    ) -> Usuario:
        db.add(usuario)
        db.flush()
        db.refresh(usuario)

        return usuario

    @staticmethod
    def nombres_por_id(db: Session, usuario_ids: set[int]) -> dict[int, str]:
        sentencia = select(Usuario.id, Usuario.nombre).where(Usuario.id.in_(usuario_ids))
        return {usuario_id: nombre for usuario_id, nombre in db.execute(sentencia)}

    @staticmethod
    def listar(db: Session) -> list[Usuario]:
        sentencia = select(Usuario).order_by(Usuario.activo.desc(), Usuario.nombre)
        return list(db.scalars(sentencia).all())

    @staticmethod
    def bloquear_administradores(db: Session) -> list[Usuario]:
        """Administradores activos, reservados hasta el commit."""
        sentencia = (
            select(Usuario)
            .where(Usuario.rol == "administrador", Usuario.activo)
            .order_by(Usuario.id)
            .with_for_update()
        )
        return list(db.scalars(sentencia).all())
