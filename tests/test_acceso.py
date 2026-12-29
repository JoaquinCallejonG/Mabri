"""Quién puede entrar a cada pantalla."""

import pytest

from app.services.producto_service import ProductoService
from tests.conftest import CLAVE

PANTALLAS = [
    "/dashboard",
    "/caja",
    "/productos",
    "/inventario",
    "/clientes",
    "/facturas",
    "/proveedores",
    "/usuarios",
]


@pytest.mark.parametrize("ruta", PANTALLAS + ["/avisos"])
def test_pantalla_exige_sesion(cliente, ruta):
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/auth/login"


@pytest.mark.parametrize(
    ("accion", "datos"),
    [
        ("crear", {"nombre": "Intruso"}),
        ("{id}/editar", {"nombre": "Intruso"}),
        ("{id}/eliminar", {}),
    ],
)
def test_sin_sesion_no_se_toca_un_producto(db, cliente, crear_producto, accion, datos):
    producto = crear_producto(nombre="Pan")
    respuesta = cliente.post(f"/productos/{accion.format(id=producto.id)}", data=datos)
    assert respuesta.headers["location"] == "/auth/login"
    productos = ProductoService.listar_activos(db)
    assert [p.nombre for p in productos] == ["Pan"]


def test_se_muestra_el_nombre_de_quien_entro(cliente_autenticado):
    for ruta in ("/dashboard", "/productos"):
        pagina = cliente_autenticado.get(ruta).text
        assert "Dueña de prueba" in pagina
        assert "Joaquín" not in pagina


@pytest.mark.parametrize("ruta", PANTALLAS)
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
