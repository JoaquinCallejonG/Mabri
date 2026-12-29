"""M-35 y M-36: botones de la cámara en su lugar y lo que necesitan para cargar."""

import re
from pathlib import Path

import pytest

ESTATICOS = Path("app/static")


@pytest.mark.parametrize(
    ("ruta", "botones"),
    [
        ("/caja", ['id="escanear-venta"']),
        ("/facturas", ['id="escanear-factura"']),
        ("/inventario", ['data-escanear-en="#inventory-product-search"']),
        (
            "/productos",
            [
                'data-escanear-en="#products-search"',
                'data-escanear-en="#create-code"',
                'data-escanear-en="#edit-code"',
            ],
        ),
    ],
)
def test_cada_pantalla_ofrece_la_camara(
    cliente_autenticado, caja_abierta, ruta, botones
):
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
