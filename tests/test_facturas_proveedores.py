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


@pytest.mark.xfail(
    strict=True, reason="M-07: la misma factura se puede ingresar dos veces"
)
def test_misma_factura_no_suma_stock_dos_veces(
    db, usuario, proveedor, crear_producto
):
    producto = crear_producto(stock=0)
    comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    try:
        comprar(db, usuario, proveedor, [(producto, 5, 1000)])
    except ValueError:
        db.rollback()
    db.refresh(producto)
    assert producto.stock == 5


@pytest.mark.xfail(
    strict=True, reason="M-19: el total facturado incluye facturas anuladas"
)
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
