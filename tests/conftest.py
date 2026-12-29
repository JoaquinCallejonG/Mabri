"""
Base común de las pruebas de Mabri.

Las pruebas corren contra PostgreSQL real (no SQLite): la boleta usa una
secuencia propia de Postgres. Nunca usan la base de trabajo: hace falta
TEST_DATABASE_URL y el nombre de esa base debe terminar en `_test`.
"""

import os
from itertools import count

import pytest
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    pytest.exit(
        "Falta TEST_DATABASE_URL. Ejemplo: "
        "postgresql+psycopg://usuario:clave@localhost:5432/mabri_test",
        returncode=2,
    )

if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
    pytest.exit(
        "TEST_DATABASE_URL debe apuntar a una base cuyo nombre termine en _test.",
        returncode=2,
    )

# Se definen antes de importar la app: Settings se lee al importar.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "clave-solo-para-pruebas"
os.environ["APP_ENV"] = "testing"
os.environ["APP_DEBUG"] = "false"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.security import crear_password_hash  # noqa: E402
from app.database import engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Producto, Usuario  # noqa: E402
from app.services.caja_service import CajaService  # noqa: E402

CLAVE = "clave-de-prueba"


@pytest.fixture(scope="session", autouse=True)
def esquema():
    """Aplica las migraciones reales, así también quedan probadas."""
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def db():
    """
    Sesión envuelta en una transacción externa: aunque el código haga
    commit, al terminar cada prueba se revierte todo.
    """
    with engine.connect() as conexion:
        transaccion = conexion.begin()
        sesion = Session(
            bind=conexion,
            autoflush=False,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield sesion
        finally:
            sesion.close()
            transaccion.rollback()


@pytest.fixture
def usuario(db):
    usuario = Usuario(
        nombre="Dueña de prueba",
        nombre_usuario="admin_prueba",
        password_hash=crear_password_hash(CLAVE),
        rol="administrador",
    )
    db.add(usuario)
    db.commit()
    return usuario


@pytest.fixture
def cajero(db):
    cajero = Usuario(
        nombre="Cajero de prueba",
        nombre_usuario="cajero_prueba",
        password_hash=crear_password_hash(CLAVE),
        rol="cajero",
    )
    db.add(cajero)
    db.commit()
    return cajero


@pytest.fixture
def crear_producto(db):
    codigos = count(1)

    def _crear(**datos) -> Producto:
        valores = {
            "nombre": "Producto de prueba",
            "codigo_barras": f"TEST-{next(codigos)}",
            "categoria": "Pruebas",
            "costo_unitario": 800,
            "porcentaje_ganancia": 25,
            "precio": 1000,
            "stock": 10,
            "stock_minimo": 2,
        }
        valores.update(datos)
        producto = Producto(**valores)
        db.add(producto)
        db.commit()
        return producto

    return _crear


@pytest.fixture
def caja_abierta(db, usuario):
    return CajaService.abrir_caja(
        db, turno="mañana", monto_inicial=20000, usuario_id=usuario.id
    )


@pytest.fixture
def cliente(db):
    """Navegador sin sesión iniciada."""
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app, follow_redirects=False)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def cliente_autenticado(cliente, usuario):
    respuesta = cliente.post(
        "/auth/login",
        data={"identificador": usuario.nombre_usuario, "password": CLAVE},
    )
    assert respuesta.status_code == 303
    return cliente


@pytest.fixture
def cliente_cajero(cliente, cajero):
    respuesta = cliente.post(
        "/auth/login",
        data={"identificador": cajero.nombre_usuario, "password": CLAVE},
    )
    assert respuesta.status_code == 303
    return cliente
