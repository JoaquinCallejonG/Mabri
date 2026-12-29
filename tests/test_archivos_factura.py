"""El respaldo de la factura se guarda comprimido y solo se ve con sesión."""

import io

import pytest
from PIL import Image

from app.config import get_settings
from app.services.archivo_service import MAX_BYTES, ArchivoService
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401

PDF = b"%PDF-1.4\n%%EOF"


@pytest.fixture(autouse=True)
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "archivos_dir", str(tmp_path))
    return tmp_path


@pytest.fixture
def factura(db, usuario, proveedor, crear_producto):  # noqa: F811
    return comprar(db, usuario, proveedor, [(crear_producto(), 1, 1000)])


def foto(ancho=4000, alto=3000, formato="JPEG", modo="RGB"):
    salida = io.BytesIO()
    Image.effect_noise((ancho, alto), 60).convert(modo).save(salida, formato)
    return salida.getvalue()


def test_fotos_quedan_en_un_pdf_mas_liviano():
    fotos = [foto(), foto(800, 1000, "PNG", "RGBA")]
    pdf = ArchivoService.preparar(fotos)
    assert pdf.startswith(b"%PDF-")
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") == 2
    assert len(pdf) < len(fotos[0])


@pytest.mark.parametrize(
    "archivos",
    [[b"MZ programa"], [b"<svg onload=alert(1)>"], [PDF, PDF], [PDF, b"x"],
     [b"%PDF-" + b"0" * MAX_BYTES], [b"\xff\xd8\xff\xe0 cortada"]],
)
def test_rechaza_lo_que_no_es_una_factura(archivos):
    with pytest.raises(ValueError):
        ArchivoService.preparar(archivos)


def test_escaneo_gris_de_16_bits_no_queda_en_blanco():
    salida = io.BytesIO()
    Image.new("I;16", (50, 50), 20000).save(salida, "PNG")
    pagina = ArchivoService._achicar(salida.getvalue())
    assert abs(pagina.getpixel((10, 10))[0] - 78) <= 1


def test_sin_archivo_no_guarda_nada():
    assert ArchivoService.preparar([]) is None
    assert ArchivoService.preparar([b""]) is None


def test_adjuntar_ver_y_reemplazar(db, cliente_cajero, factura, carpeta):
    ruta = f"/facturas/{factura.id}/archivo"
    assert "No+se+encontr" in cliente_cajero.get(ruta).headers["location"]
    cliente_cajero.post(ruta, files={"archivos": ("f.pdf", PDF, "application/pdf")})
    respuesta = cliente_cajero.get(ruta)
    assert (respuesta.content, respuesta.headers["content-type"]) == (PDF, "application/pdf")
    assert "Ver documento" in cliente_cajero.get("/facturas").text

    malo = cliente_cajero.post(ruta, files={"archivos": ("f.pdf", b"nada", "application/pdf")})
    assert "error=" in malo.headers["location"]
    cliente_cajero.post(ruta, files={"archivos": ("f.jpg", foto(300, 300), "image/jpeg")})
    db.expire_all()
    assert cliente_cajero.get(ruta).content != PDF
    assert len(list(carpeta.rglob("*.pdf"))) == 2  # el anterior se conserva

    cliente_cajero.post("/auth/logout")
    assert cliente_cajero.get(ruta).headers["location"] == "/auth/login"


@pytest.mark.parametrize("rut", ["1", "76.123.456-0 Almacén de la esquina"])
def test_factura_rechazada_no_deja_archivo(cliente_autenticado, carpeta, rut):
    respuesta = cliente_autenticado.post(
        "/facturas/crear",
        data={"proveedor_id": 0, "numero_factura": "1", "rut_empresa": rut,
              "fecha_emision": "2026-09-01", "lineas_json": "[]"},
        files={"archivos": ("f.pdf", PDF, "application/pdf")},
    )
    assert "error=" in respuesta.headers["location"]
    assert list(carpeta.rglob("*.pdf")) == []


def test_no_sale_de_su_carpeta(carpeta):
    (carpeta.parent / "secreto.pdf").write_bytes(PDF)
    assert ArchivoService.ubicar("../secreto.pdf") is None
