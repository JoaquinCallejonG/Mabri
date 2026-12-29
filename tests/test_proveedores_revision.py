"""M-19b y M-22: proveedores bien registrados y sin repetir."""

import pytest

from app.core import rut
from app.models import Proveedor
from app.services.proveedor_service import ProveedorService
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401


@pytest.mark.parametrize(
    ("escrito", "guardado"),
    [
        ("761234560", "76.123.456-0"),
        (" 76123456-0 ", "76.123.456-0"),
        ("12.345.678-5", "12.345.678-5"),
        ("6-k", None),
        ("20.347.878-k", "20.347.878-K"),
        ("76.123.456-7", None),
        ("", None),
        ("hola", None),
    ],
)
def test_rut(escrito, guardado):
    if guardado is None:
        assert not rut.es_valido(escrito)
        with pytest.raises(ValueError):
            rut.formatear(escrito)
    else:
        assert rut.formatear(escrito) == guardado


@pytest.mark.parametrize("escrito", ["76.123.456-0", "76123456-0", "761234560", " 076.123.456-0"])
def test_mismo_rut_escrito_distinto_es_el_mismo_proveedor(db, proveedor, escrito):  # noqa: F811
    with pytest.raises(ValueError, match="es Distribuidora"):
        ProveedorService.crear_proveedor(db, escrito, "Otro nombre")


def test_la_base_tambien_impide_el_rut_repetido(db, proveedor):  # noqa: F811
    """Si dos personas guardan a la vez, decide el índice."""
    db.add(Proveedor(rut="76123456-0", nombre="A la vez", estado="activo"))
    with pytest.raises(ValueError, match="Ya existe un proveedor"):
        ProveedorService._confirmar(db, Proveedor())


def test_editar_no_permite_tomar_el_rut_de_otro(db, proveedor):  # noqa: F811
    otro = ProveedorService.crear_proveedor(db, "12.345.678-5", "Panadería")
    with pytest.raises(ValueError, match="es Distribuidora"):
        ProveedorService.modificar_proveedor(db, otro.id, rut="761234560")
    assert otro.rut == "12.345.678-5"


def test_revision_dice_que_falta_y_que_se_repite(db, proveedor):  # noqa: F811
    revision = ProveedorService.revisar_datos(
        db, {"nombre": " DISTRIBUIDORA. ", "rut": "123456785", "telefono": "", "direccion": ""}
    )
    assert revision["errores"] == []
    assert revision["datos"]["rut"] == "12.345.678-5"
    assert revision["advertencias"] == [
        "Ya hay un proveedor llamado Distribuidora, con RUT 76.123.456-0.",
        "Falta un teléfono o correo para contactarlo.",
        "Falta la dirección.",
    ]


def test_proveedor_por_revisar_hasta_completarlo(db, proveedor):  # noqa: F811
    assert ProveedorService.por_revisar(proveedor) == ["Sin teléfono ni correo", "Sin dirección"]
    ProveedorService.modificar_proveedor(db, proveedor.id, telefono="+56 9 1", direccion="Calle 1")
    assert ProveedorService.por_revisar(proveedor) == []


def test_rut_antiguo_invalido_se_puede_completar_sin_trabarse(db):
    antiguo = Proveedor(rut="76.123.456-7", nombre="Antiguo", estado="activo")
    db.add(antiguo)
    db.commit()
    ProveedorService.modificar_proveedor(db, antiguo.id, telefono="123")
    assert antiguo.telefono == "123"
    assert "RUT no válido" in ProveedorService.por_revisar(antiguo)
    with pytest.raises(ValueError, match="no es válido"):
        ProveedorService.modificar_proveedor(db, antiguo.id, rut="1-1")


def test_revisar_no_guarda_nada(db, cliente_autenticado):
    respuesta = cliente_autenticado.get("/proveedores/revisar?nombre=Nuevo&rut=761234560")
    assert respuesta.json()["errores"] == []
    assert db.query(Proveedor).count() == 0


def test_desactivado_no_se_ofrece_ni_recibe_facturas(
    db, usuario, cliente_autenticado, proveedor, crear_producto  # noqa: F811
):
    ProveedorService.desactivar_proveedor(db, proveedor.id)
    assert f'<option value="{proveedor.id}">' not in cliente_autenticado.get("/facturas").text
    with pytest.raises(ValueError, match="está desactivado"):
        comprar(db, usuario, proveedor, [(crear_producto(), 1, 100)])


def test_rut_de_un_desactivado_pide_reactivarlo(db, proveedor):  # noqa: F811
    ProveedorService.desactivar_proveedor(db, proveedor.id)
    with pytest.raises(ValueError, match="Reactívalo"):
        ProveedorService.crear_proveedor(db, "76123456-0", "Distribuidora")
    ProveedorService.reactivar_proveedor(db, proveedor.id)
    assert proveedor.estado == "activo"


def test_no_se_vuelve_a_una_pagina_ajena(cliente_autenticado):
    respuesta = cliente_autenticado.post(
        "/proveedores/crear",
        data={"nombre": "X", "rut": "76.123.456-0", "origen": "https://otro.sitio"},
    )
    assert respuesta.headers["location"].startswith("/proveedores?")
