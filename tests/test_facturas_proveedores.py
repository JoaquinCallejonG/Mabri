"""Compras a proveedores: la mercadería entra al stock con su costo."""

import json
from datetime import date

import pytest
from sqlalchemy import func, select

from app.models import FacturaCompra, MovimientoInventario
from app.repositories.factura_repository import FacturaRepository
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from app.services.proveedor_service import ProveedorService


@pytest.fixture
def proveedor(db):
    return ProveedorService.crear_proveedor(db, "76.123.456-7", "Distribuidora")


def comprar(db, usuario, proveedor, lineas, **extra):
    datos = {"numero_factura": "100", "fecha_emision": date(2026, 9, 1)}
    datos.update(extra)
    return FacturaService.crear_factura(
        db,
        proveedor_id=proveedor.id,
        rut_empresa="11.111.111-1",
        detalles=[
            {"producto_id": p.id, "cantidad": c, "costo_unitario": costo}
            for p, c, costo in lineas
        ],
        usuario_id=usuario.id,
        **datos,
    )


def test_compra_suma_stock_y_calcula_montos(
    db, usuario, proveedor, crear_producto
):
    arroz = crear_producto(stock=10)
    leche = crear_producto(stock=0)

    factura = comprar(db, usuario, proveedor, [(arroz, 5, 1000), (leche, 10, 500)])

    assert (factura.monto_neto, factura.iva, factura.monto_total) == (
        10000,
        1900,
        11900,
    )
    assert (arroz.stock, leche.stock) == (15, 10)
    detalles = FacturaRepository.listar_detalles(db, factura.id)
    assert [d.cantidad_disponible for d in detalles] == [5, 10]


@pytest.mark.parametrize(("cantidad", "costo"), [(0, 100), (-1, 100), (1, -1)])
def test_compra_invalida_no_deja_rastro(
    db, usuario, proveedor, crear_producto, cantidad, costo
):
    producto = crear_producto(stock=10)
    with pytest.raises(ValueError):
        comprar(db, usuario, proveedor, [(producto, 1, 100), (producto, cantidad, costo)])
    db.rollback()
    db.refresh(producto)
    assert producto.stock == 10
    assert db.scalar(select(func.count()).select_from(FacturaCompra)) == 0


def test_anular_compra_devuelve_el_stock_una_sola_vez(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto(stock=10)
    factura = comprar(db, usuario, proveedor, [(producto, 5, 1000)])

    FacturaService.anular_factura(db, factura.id, usuario.id)

    assert producto.stock == 10
    assert FacturaRepository.listar_lotes_disponibles(db, producto.id) == []
    with pytest.raises(ValueError, match="ya está anulada"):
        FacturaService.anular_factura(db, factura.id, usuario.id)
    with pytest.raises(ValueError, match="anulada"):
        FacturaService.marcar_pagada(db, factura.id)


def test_no_se_anula_una_compra_ya_vendida(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto(stock=0)
    factura = comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    InventarioService.registrar_movimiento(
        db, producto.id, "salida", 3, usuario.id
    )

    with pytest.raises(ValueError, match="Stock insuficiente"):
        FacturaService.anular_factura(db, factura.id, usuario.id)
    db.rollback()
    db.refresh(factura)
    db.refresh(producto)

    assert (factura.estado, producto.stock) == ("pendiente", 2)


def test_lotes_salen_del_mas_antiguo_al_mas_nuevo(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto()
    comprar(db, usuario, proveedor, [(producto, 1, 900)],
            numero_factura="2", fecha_emision=date(2026, 9, 5))
    comprar(db, usuario, proveedor, [(producto, 1, 700)],
            numero_factura="1", fecha_emision=date(2026, 8, 1))
    lotes = FacturaRepository.listar_lotes_disponibles(db, producto.id)
    assert [lote.costo_unitario for lote in lotes] == [700, 900]


def test_rut_de_proveedor_no_se_repite(db, proveedor):
    with pytest.raises(ValueError, match="Ya existe"):
        ProveedorService.crear_proveedor(db, "76.123.456-7", "Otra")


def test_factura_desde_el_formulario(
    db, cliente_autenticado, proveedor, crear_producto
):
    producto = crear_producto(stock=0)
    respuesta = cliente_autenticado.post(
        "/facturas/crear",
        data={
            "proveedor_id": proveedor.id,
            "numero_factura": "555",
            "rut_empresa": "11.111.111-1",
            "fecha_emision": "2026-09-01",
            "lineas_json": json.dumps(
                [{"producto_id": producto.id, "cantidad": 4, "costo_unitario": 250}]
            ),
        },
    )
    assert "mensaje=" in respuesta.headers["location"]
    db.refresh(producto)
    assert producto.stock == 4
    assert db.scalar(select(func.count()).select_from(MovimientoInventario)) == 1
    assert "555" in cliente_autenticado.get("/facturas").text
    assert "555" in cliente_autenticado.get(f"/proveedores/{proveedor.id}").text


@pytest.mark.parametrize("repetido", ["100", " 100 ", "00100", "1.00"])
def test_misma_factura_no_suma_stock_dos_veces(
    db, usuario, proveedor, crear_producto, repetido
):
    producto = crear_producto(stock=0)
    comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    with pytest.raises(ValueError, match="Ya ingresaste la factura"):
        comprar(db, usuario, proveedor, [(producto, 5, 1000)], numero_factura=repetido)
    db.rollback()
    db.refresh(producto)
    assert producto.stock == 5
    assert db.scalar(select(func.count()).select_from(FacturaCompra)) == 1


def test_factura_antigua_con_puntos_tambien_cuenta(
    db, usuario, proveedor, crear_producto
):
    """Antes el número se guardaba tal como se escribía."""
    factura = comprar(db, usuario, proveedor, [(crear_producto(), 5, 1000)])
    factura.numero_factura = " 01.234 "
    db.commit()
    with pytest.raises(ValueError, match="Ya ingresaste"):
        comprar(db, usuario, proveedor, [(crear_producto(), 5, 1000)], numero_factura="1234")


def test_otro_proveedor_puede_usar_el_mismo_numero(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto(stock=0)
    otro = ProveedorService.crear_proveedor(db, "77.000.000-0", "Otra")
    comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    comprar(db, usuario, otro, [(producto, 2, 1000)])
    assert producto.stock == 7


def test_factura_anulada_se_puede_volver_a_ingresar(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto(stock=0)
    primera = comprar(db, usuario, proveedor, [(producto, 50, 1000)])
    FacturaService.anular_factura(db, primera.id, usuario.id)
    comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    assert producto.stock == 5
    with pytest.raises(ValueError, match="Ya ingresaste"):
        comprar(db, usuario, proveedor, [(producto, 5, 1000)])


def test_la_base_impide_la_duplicada_aunque_falle_la_consulta_previa(
    db, usuario, proveedor, crear_producto, monkeypatch
):
    """Dos envíos a la vez: ambos consultan antes de que el otro guarde."""
    producto = crear_producto(stock=0)
    comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    monkeypatch.setattr(
        FacturaRepository, "buscar_vigente", lambda *args, **kwargs: None
    )
    with pytest.raises(ValueError, match="ya está ingresada"):
        comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    db.refresh(producto)
    assert producto.stock == 5


@pytest.mark.parametrize("numero", ["", "  ", "0", "ABC", "12-A", "12345678901"])
def test_numero_de_factura_invalido(db, usuario, proveedor, crear_producto, numero):
    with pytest.raises(ValueError, match="número de factura"):
        comprar(db, usuario, proveedor, [(crear_producto(), 1, 100)], numero_factura=numero)


def test_aviso_de_factura_duplicada(
    db, usuario, cliente, cliente_autenticado, proveedor, crear_producto
):
    factura = comprar(db, usuario, proveedor, [(crear_producto(), 1, 1000)])

    def consultar(proveedor_id, numero):
        return cliente_autenticado.get(
            "/facturas/duplicada",
            params={"proveedor_id": proveedor_id, "numero_factura": numero},
        ).json()

    aviso = consultar(proveedor.id, "0100")
    assert aviso["duplicada"] is True
    assert "$1.190" in aviso["mensaje"] and "01-09-2026" in aviso["mensaje"]
    assert consultar(proveedor.id, "101") == {"duplicada": False}
    assert consultar(proveedor.id, "ABC") == {"duplicada": False}
    FacturaService.anular_factura(db, factura.id, usuario.id)
    assert consultar(proveedor.id, "100") == {"duplicada": False}


def test_limites_de_la_compra(db, usuario, proveedor, crear_producto):
    producto = crear_producto(stock=0)
    comprar(db, usuario, proveedor, [(producto, 10_000, 100)])
    assert producto.stock == 10_000
    comprar(db, usuario, proveedor, [(producto, 1, 1_000_000)], numero_factura="101")

    for cantidad, costo, texto in [
        (10_001, 100, "10.000 unidades"),
        (1, 1_000_001, "1.000.000"),
        (10_000, 1_000_000, "100.000.000"),
        (2.5, 100, "números enteros"),
        (True, 100, "números enteros"),
    ]:
        with pytest.raises(ValueError, match=texto):
            comprar(db, usuario, proveedor, [(producto, cantidad, costo)], numero_factura="102")


@pytest.mark.parametrize("iva", [-1, 101, float("inf"), float("nan")])
def test_iva_fuera_de_rango(db, usuario, proveedor, crear_producto, iva):
    with pytest.raises(ValueError, match="IVA"):
        comprar(db, usuario, proveedor, [(crear_producto(), 1, 100)], porcentaje_iva=iva)


def test_total_facturado_suma_solo_las_vigentes(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto()
    comprar(db, usuario, proveedor, [(producto, 1, 1000)])
    anulada = comprar(db, usuario, proveedor, [(producto, 1, 5000)], numero_factura="101")
    FacturaService.anular_factura(db, anulada.id, usuario.id)
    assert FacturaService.obtener_resumen(db) == {
        "cantidad_facturas": 2,
        "total_neto": 1000,
        "total_iva": 190,
        "total_facturado": 1190,
        "pendientes": 1,
    }


def test_total_facturado_no_cuenta_anuladas(
    db, usuario, cliente_autenticado, proveedor, crear_producto, monkeypatch
):
    from app.routes import facturas as ruta

    factura = comprar(db, usuario, proveedor, [(crear_producto(), 1, 1000)])
    FacturaService.anular_factura(db, factura.id, usuario.id)

    contexto = {}
    original = ruta.templates.TemplateResponse

    def capturar(*args, **kwargs):
        contexto.update(kwargs["context"])
        return original(*args, **kwargs)

    monkeypatch.setattr(ruta.templates, "TemplateResponse", capturar)
    cliente_autenticado.get("/facturas")
    assert contexto["resumen"]["total_facturado"] == 0


@pytest.mark.xfail(
    strict=True,
    reason="M-19: al desactivar un proveedor sus facturas pierden el nombre",
)
def test_factura_conserva_nombre_de_proveedor_desactivado(
    db, usuario, cliente_autenticado, proveedor, crear_producto
):
    comprar(db, usuario, proveedor, [(crear_producto(), 1, 1000)])
    ProveedorService.desactivar_proveedor(db, proveedor.id)
    assert "Distribuidora" in cliente_autenticado.get("/facturas").text
