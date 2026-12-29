from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import crear_password_hash
from app.models.usuario import Usuario
from app.repositories.usuario_repository import UsuarioRepository

ADMINISTRADOR = "administrador"
CAJERO = "cajero"
ROLES = {CAJERO: "Cajero", ADMINISTRADOR: "Administrador"}


class UsuarioService:
    @staticmethod
    def listar(db: Session) -> list[Usuario]:
        return UsuarioRepository.listar(db)

    @staticmethod
    def crear(
        db: Session, nombre: str, nombre_usuario: str, password: str, rol: str
    ) -> Usuario:
        nombre, nombre_usuario = nombre.strip(), nombre_usuario.strip().lower()
        if not nombre or len(nombre) > 120:
            raise ValueError("Escribe el nombre de la persona, hasta 120 letras.")
        if not nombre_usuario or len(nombre_usuario) > 50 or " " in nombre_usuario:
            raise ValueError("El usuario va sin espacios y con hasta 50 letras.")
        if rol not in ROLES:
            raise ValueError("Elige si es cajero o administrador.")
        if UsuarioRepository.buscar_por_nombre_usuario(db, nombre_usuario):
            raise ValueError(f"Ya existe el usuario {nombre_usuario}.")

        usuario = Usuario(
            nombre=nombre,
            nombre_usuario=nombre_usuario,
            password_hash=crear_password_hash(password),
            rol=rol,
            activo=True,
        )
        try:
            UsuarioRepository.crear(db, usuario)
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise ValueError(f"Ya existe el usuario {nombre_usuario}.") from error
        return usuario

    @staticmethod
    def modificar(
        db: Session, usuario_id: int, rol: str, activo: bool, password: str = ""
    ) -> Usuario:
        """La clave solo cambia si se escribe una nueva."""
        if rol not in ROLES:
            raise ValueError("Elige si es cajero o administrador.")

        # Se reservan los administradores, para que dos cambios a la vez no
        # dejen a Mabri sin ninguno.
        administradores = UsuarioRepository.bloquear_administradores(db)
        usuario = UsuarioRepository.buscar_por_id(db, usuario_id)
        if usuario is None:
            raise ValueError("Usuario no encontrado.")

        sigue = activo and rol == ADMINISTRADOR
        if not sigue and [a.id for a in administradores] == [usuario_id]:
            raise ValueError("Debe quedar al menos un administrador activo.")

        usuario.rol = rol
        usuario.activo = activo
        if password:
            usuario.password_hash = crear_password_hash(password)
        db.commit()
        return usuario
