"""Quién puede entrar a cada pantalla."""

import pytest

from tests.conftest import CLAVE


@pytest.mark.parametrize("ruta", ["/caja", "/inventario", "/facturas", "/proveedores"])
def test_pantalla_exige_sesion(cliente, ruta):
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/auth/login"


@pytest.mark.xfail(
    strict=True, reason="M-02: la pantalla se abre sin iniciar sesión"
)
@pytest.mark.parametrize("ruta", ["/dashboard", "/productos"])
def test_pantalla_que_hoy_no_exige_sesion(cliente, ruta):
    assert cliente.get(ruta).status_code == 303


@pytest.mark.xfail(
    strict=True, reason="M-02: se puede desactivar un producto sin sesión"
)
def test_eliminar_producto_exige_sesion(db, cliente, crear_producto):
    producto = crear_producto()
    cliente.post(f"/productos/{producto.id}/eliminar")
    db.refresh(producto)
    assert producto.activo


@pytest.mark.parametrize(
    "ruta", [
        "/dashboard",
        "/productos",
        "/facturas",
        "/proveedores",
        "/inventario",
        "/caja",
    ],
)
def test_pantallas_cargan_con_sesion(
    cliente_autenticado, crear_producto, ruta
):
    crear_producto()
    assert cliente_autenticado.get(ruta).status_code == 200


def test_login_rechaza_clave_incorrecta(cliente, usuario):
    respuesta = cliente.post(
        "/auth/login",
        data={"identificador": usuario.nombre_usuario, "password": "otra-clave"},
    )
    assert respuesta.status_code == 401


def test_usuario_inactivo_no_entra(db, cliente, usuario):
    usuario.activo = False
    db.commit()
    respuesta = cliente.post(
        "/auth/login",
        data={"identificador": usuario.nombre_usuario, "password": CLAVE},
    )
    assert respuesta.status_code == 401
