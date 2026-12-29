"""V-01 y V-02: los colores viven solo en tema.css y se leen bien."""

import colorsys
import re
from pathlib import Path

import pytest

CSS = Path("app/static/css")
TEMA = (CSS / "tema.css").read_text(encoding="utf-8")
VARIABLES = dict(re.findall(r"--([\w-]+):\s*([^;]+);", TEMA))
HOJAS = [hoja for hoja in sorted(CSS.glob("*.css")) if hoja.name != "tema.css"]


@pytest.mark.parametrize("hoja", HOJAS, ids=lambda hoja: hoja.name)
def test_ninguna_pantalla_escribe_colores_a_mano(hoja):
    texto = re.sub(r"/\*.*?\*/", "", hoja.read_text(encoding="utf-8"), flags=re.S)
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?)\(\s*\d[^)]*\)", texto) == []
    assert all(linea.count("(") == linea.count(")") for linea in re.split("[;{}]", texto))
    propias = set(re.findall(r"--([\w-]+):", texto))
    usadas = set(re.findall(r"var\(--([\w-]+)", texto))
    assert usadas - propias - VARIABLES.keys() == set()


def canales_de(nombre):
    valor = VARIABLES[nombre]
    while valor.startswith("var("):
        valor = VARIABLES[valor[6:-1]]
    return [int(valor[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def test_no_quedan_verdes():
    """Joaquín lo pidió: la paleta es de azules y amarillos."""
    for nombre, valor in VARIABLES.items():
        if re.fullmatch(r"#[0-9a-f]{6}", valor):
            tono, _, saturacion = colorsys.rgb_to_hls(*canales_de(nombre))
            assert saturacion < 0.1 or not 70 < tono * 360 < 180, nombre


def luminosidad(nombre):
    canales = canales_de(nombre)
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize(
    ("texto", "fondos"),
    [
        ("texto", "fondo fondo-marcado superficie principal-suave"),
        ("texto-secundario", "fondo superficie superficie-suave principal-tenue principal-suave"),
        ("texto-tenue", "fondo superficie superficie-suave"),
        ("principal", "superficie principal-suave principal-tenue"),
        ("sobre-oscuro", "azul-500 principal principal-oscuro error error-oscuro"),
        ("sobre-accion", "accion accion-fuerte"),
        ("error", "superficie error-suave"),
        ("error-oscuro", "error-suave"),
        ("alerta", "superficie alerta-suave"),
        ("exito", "superficie exito-suave principal-tenue"),
    ],
)
def test_los_textos_se_leen(texto, fondos):
    """Contraste mínimo 4,5 a 1."""
    for fondo in fondos.split():
        claro, oscuro = sorted((luminosidad(texto), luminosidad(fondo)), reverse=True)
        contraste = (claro + 0.05) / (oscuro + 0.05)
        assert contraste >= 4.5, f"{texto} sobre {fondo}: {contraste:.1f}"


def test_los_grosores_salen_del_tema():
    """Negro solo en títulos y números: ninguna hoja escribe un grosor a mano."""
    for hoja in CSS.glob("*.css"):
        if hoja.name != "tema.css":
            assert not re.search(r"font-weight:\s*\d", hoja.read_text()), hoja.name
