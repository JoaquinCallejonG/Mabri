"""M-35 y M-36: botones de la cámara en su lugar y lo que necesitan para cargar."""

import re
from pathlib import Path

import pytest

from app.services.bodega_service import BodegaService

ESTATICOS = Path("app/static")


@pytest.mark.parametrize(
    ("ruta", "botones"),
    [
        ("/caja", ['id="escanear-venta"']),
        ("/facturas", ['id="escanear-factura"']),
        (
            "/inventario",
            [
                'data-escanear-en="#inventory-product-search"',
                'data-escanear-en="#movement-product"',
            ],
        ),
        ("/bodegas", ['data-escanear-en="#mover-producto"']),
        (
            "/productos",
            [
                'id="escanear-producto"',
                'data-escanear-en="#create-code"',
                'data-escanear-en="#edit-code"',
            ],
        ),
    ],
)
def test_cada_pantalla_ofrece_escanear(
    db, cliente_autenticado, caja_abierta, crear_producto, ruta, botones
):
    crear_producto(codigo_barras="7801610001196")
    BodegaService.guardar(db, "Patio")
    html = cliente_autenticado.get(ruta).text
    assert "js/escaner.js" in html
    for boton in botones:
        assert boton in html
    # El campo donde se escribe el código existe.
    for campo in re.findall(r'data-escanear-en="#([\w-]+)"', html):
        assert f'id="{campo}"' in html


def test_el_cajero_tambien_puede_escanear(cliente_cajero, caja_abierta):
    assert 'id="escanear-venta"' in cliente_cajero.get("/caja").text


def test_el_lector_se_sirve_desde_mabri(cliente):
    """Sin depender de otro sitio: si se cae ese sitio, se sigue vendiendo."""
    for archivo in ("zxing_reader.js", "zxing_reader.wasm"):
        assert cliente.get(f"/static/vendor/zxing/{archivo}").status_code == 200
    codigo = (ESTATICOS / "js/escaner.js").read_text(encoding="utf-8")
    assert "locateFile" in codigo
    assert not re.search(r"""["'`]https?://""", codigo)


def test_lo_oculto_no_se_ve(cliente_autenticado):
    """El buscador de Productos marcaba `hidden`, pero la tarjeta seguía a la vista."""
    css = (ESTATICOS / "css/adaptable.css").read_text(encoding="utf-8")
    assert re.search(r"\[hidden\]\s*{\s*display: none !important;", css)
    assert "css/adaptable.css" in cliente_autenticado.get("/productos").text


@pytest.mark.parametrize("ruta", ["/inventario", "/bodegas"])
def test_las_listas_de_productos_llevan_su_codigo(
    db, cliente_autenticado, crear_producto, ruta
):
    crear_producto(codigo_barras="7801610001196")
    BodegaService.guardar(db, "Patio")
    assert 'data-codigo="7801610001196"' in cliente_autenticado.get(ruta).text


@pytest.mark.parametrize(
    "ruta", ["/dashboard", "/caja", "/productos", "/inventario", "/facturas",
             "/proveedores", "/clientes", "/bodegas", "/usuarios", "/auth/login"]
)
def test_los_estilos_llevan_version(cliente, usuario, ruta):
    """La lupa gigante: página nueva con una hoja de estilos vieja guardada."""
    if ruta != "/auth/login":
        cliente.post(
            "/auth/login",
            data={"identificador": usuario.nombre_usuario, "password": "clave-de-prueba"},
        )
    html = cliente.get(ruta).text
    archivos = re.findall(r"/static/(?:css|js)/[^\"']+", html)
    assert archivos
    assert all(re.search(r"\?v=\d+$", archivo) for archivo in archivos), archivos


def test_la_version_sale_del_archivo(cliente):
    version = (ESTATICOS / "css/tema.css").stat().st_mtime_ns
    assert f"css/tema.css?v={version}" in cliente.get("/auth/login").text


def test_un_icono_sin_estilo_no_queda_gigante():
    tema = (ESTATICOS / "css/tema.css").read_text(encoding="utf-8")
    assert re.search(r":where\(svg\)\s*{\s*width: 1.25em;\s*height: 1.25em;", tema)
