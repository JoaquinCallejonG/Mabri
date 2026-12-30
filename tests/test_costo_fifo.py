"""Costo real de cada venta: sale primero lo más antiguo (M-14)."""

from datetime import date

import pytest
from sqlalchemy import select

from app.models import FacturaDetalle, VentaDetalle
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from app.services.venta_service import VentaService
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401
from tests.test_ventas_caja import vender


def costo(db, venta):
    return db.scalars(
        select(VentaDetalle.costo_total)
        .where(VentaDetalle.venta_id == venta.id)
        .order_by(VentaDetalle.id)
    ).all()


def saldos(db, producto):
    return db.scalars(
        select(FacturaDetalle.cantidad_disponible)
        .where(FacturaDetalle.producto_id == producto.id)
        .order_by(FacturaDetalle.id)
    ).all()


@pytest.fixture
def dos_compras(db, usuario, proveedor, crear_producto):  # noqa: F811
    producto = crear_producto(stock=0, costo_unitario=500)
    facturas = [
        comprar(db, usuario, proveedor, [(producto, 5, valor)],
                numero_factura=numero, fecha_emision=date(2026, mes, 1))
        for numero, valor, mes in [("1", 700, 8), ("2", 900, 9)]
    ]
    return producto, facturas


def test_costo_sale_del_lote_mas_antiguo(db, usuario, caja_abierta, dos_compras):
    producto, _ = dos_compras
    venta = vender(db, usuario, [(producto, 6)])
    assert costo(db, venta) == [4400]
    assert saldos(db, producto) == [0, 4]


def test_mismo_producto_en_dos_lineas_no_repite_lote(
    db, usuario, caja_abierta, dos_compras
):
    producto, _ = dos_compras
    venta = vender(db, usuario, [(producto, 4), (producto, 2)])
    assert costo(db, venta) == [2800, 1600]


def test_anular_devuelve_a_los_mismos_lotes(db, usuario, caja_abierta, dos_compras):
    producto, _ = dos_compras
    venta = vender(db, usuario, [(producto, 6)])
    VentaService.anular_venta(db, venta.id, usuario.id, "Error de prueba")
    assert saldos(db, producto) == [5, 5]
    assert producto.stock == 10
    assert costo(db, vender(db, usuario, [(producto, 6)])) == [4400]


def test_el_costo_guardado_no_cambia_despues(
    db, usuario, proveedor, caja_abierta, dos_compras  # noqa: F811
):
    producto, _ = dos_compras
    venta = vender(db, usuario, [(producto, 1)])
    producto.costo_unitario = 9999
    db.commit()
    comprar(db, usuario, proveedor, [(producto, 5, 5000)], numero_factura="3")
    assert costo(db, venta) == [700]


def test_stock_sin_factura_usa_el_costo_del_producto_y_sale_primero(
    db, usuario, proveedor, caja_abierta, crear_producto  # noqa: F811
):
    producto = crear_producto(stock=2, costo_unitario=600)
    comprar(db, usuario, proveedor, [(producto, 5, 700)])
    venta = vender(db, usuario, [(producto, 3)])
    assert costo(db, venta) == [2 * 600 + 700]
    assert saldos(db, producto) == [4]


def test_una_merma_tambien_gasta_el_lote_antiguo(
    db, usuario, caja_abierta, dos_compras
):
    producto, _ = dos_compras
    InventarioService.registrar_movimiento(db, producto.id, "salida", 4, usuario.id)
    assert saldos(db, producto) == [1, 5]
    InventarioService.registrar_movimiento(db, producto.id, "ajuste", 5, usuario.id)
    assert saldos(db, producto) == [0, 5]
    assert costo(db, vender(db, usuario, [(producto, 1)])) == [900]


def test_lotes_que_quedaron_llenos_antes_de_este_cambio(
    db, usuario, caja_abierta, dos_compras
):
    """Las ventas anteriores bajaron el stock sin tocar los lotes."""
    producto, _ = dos_compras
    producto.stock = 3
    db.commit()
    assert costo(db, vender(db, usuario, [(producto, 1)])) == [900]
    assert saldos(db, producto) == [0, 2]


def test_factura_con_mercaderia_vendida_no_se_anula(
    db, usuario, caja_abierta, dos_compras
):
    producto, (primera, segunda) = dos_compras
    vender(db, usuario, [(producto, 1)])
    # Hay 9 en stock, pero una unidad de la primera compra ya salió.
    with pytest.raises(ValueError, match="ya salió"):
        FacturaService.anular_factura(db, primera.id, usuario.id)
    db.rollback()
    FacturaService.anular_factura(db, segunda.id, usuario.id)
    assert producto.stock == 4
    assert saldos(db, producto) == [4, 0]


def test_venta_antigua_sin_costo_se_puede_anular(
    db, usuario, caja_abierta, dos_compras
):
    from app.models import VentaConsumo

    producto, _ = dos_compras
    venta = vender(db, usuario, [(producto, 1)])
    for consumo in db.scalars(select(VentaConsumo)).all():
        db.delete(consumo)
    db.scalar(select(VentaDetalle)).costo_total = None
    db.commit()

    assert VentaService.listar_turno(db, caja_abierta.id)[0]["costo"] is None
    VentaService.anular_venta(db, venta.id, usuario.id, "Error de prueba")
    assert producto.stock == 10
