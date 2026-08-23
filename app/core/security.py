from pwdlib import PasswordHash


password_hasher = PasswordHash.recommended()


def crear_password_hash(password: str) -> str:
    """
    Genera un hash seguro de la contraseña usando Argon2.
    """

    if not password:
        raise ValueError("La contraseña no puede estar vacía.")

    if len(password) < 8:
        raise ValueError(
            "La contraseña debe tener al menos 8 caracteres."
        )

    return password_hasher.hash(password)


def verificar_password(
    password: str,
    password_hash: str,
) -> bool:
    """
    Verifica una contraseña contra su hash almacenado.
    """

    try:
        return password_hasher.verify(
            password,
            password_hash,
        )
    except Exception:
        return False