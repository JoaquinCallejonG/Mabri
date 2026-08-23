from getpass import getpass

from sqlalchemy.exc import IntegrityError

from app.core.security import crear_password_hash
from app.database import SessionLocal
from app.models.usuario import Usuario
from app.repositories.usuario_repository import UsuarioRepository


def solicitar_password() -> str:
    while True:
        password = getpass("Contraseña: ")
        confirmacion = getpass("Repite la contraseña: ")

        if password != confirmacion:
            print("Las contraseñas no coinciden.")
            continue

        if len(password) < 8:
            print("Debe tener al menos 8 caracteres.")
            continue

        return password


def main() -> None:
    print("Creación del administrador inicial de Mabri")
    print("-" * 42)

    nombre = input("Nombre completo: ").strip()
    nombre_usuario = input("Nombre de usuario: ").strip().lower()
    correo = input("Correo opcional: ").strip().lower() or None

    if not nombre:
        print("El nombre es obligatorio.")
        return

    if not nombre_usuario:
        print("El nombre de usuario es obligatorio.")
        return

    password = solicitar_password()

    with SessionLocal() as db:
        existente = UsuarioRepository.buscar_por_nombre_usuario(
            db=db,
            nombre_usuario=nombre_usuario,
        )

        if existente is not None:
            print("Ya existe un usuario con ese nombre.")
            return

        usuario = Usuario(
            nombre=nombre,
            nombre_usuario=nombre_usuario,
            correo=correo,
            password_hash=crear_password_hash(password),
            rol="administrador",
            activo=True,
        )

        try:
            UsuarioRepository.crear(
                db=db,
                usuario=usuario,
            )
            db.commit()

        except IntegrityError:
            db.rollback()
            print(
                "No fue posible crear el usuario. "
                "El nombre o correo ya está registrado."
            )
            return

        except Exception:
            db.rollback()
            print("Ocurrió un error al crear el administrador.")
            raise

        print()
        print("Administrador creado correctamente.")
        print(f"ID: {usuario.id}")
        print(f"Usuario: {usuario.nombre_usuario}")


if __name__ == "__main__":
    main()