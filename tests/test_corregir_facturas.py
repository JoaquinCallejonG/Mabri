"""Corregir una compra mal ingresada: stock, lotes, costos y total cuadran."""

import json
from datetime import date

import pytest
from sqlalchemy import select

from app.models import MovimientoInventario
from app.repositories.factura_repository import FacturaRepository
from app.repositories.venta_repository import VentaRepository
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from app.services.venta_service import VentaService
from tests.test_costo_fifo import costo, saldos
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401
from tests.test_ventas_caja import vender


def lineas_de(db, factura):
    return [
        {"detalle_id": d.id, "producto_id": d.producto_id,
         "cantidad": d.cantidad, "costo_unitario": d.costo_unitario}
        for d in FacturaRepository.listar_detalles(db, factura.id)
    ]


def corregir(db, usuario, factura, lineas=None, **cambios):
    datos = {
        "proveedor_id": factura.proveedor_id,
        "numero_factura": factura.numero_factura,
        "rut_empresa": factura.rut_empresa,
        "fecha_emision": factura.fecha_emision,
        "fecha_vencimiento": factura.fecha_vencimiento,
        **cambios,
    }
    return FacturaService.modificar_factura(
        db, factura.id, detalles=lineas or lineas_de(db, factura),
        usuario_id=usuario.id, **datos,
    )


def montos(factura):
    return factura.monto_neto, factura.iva, factura.ajuste, factura.monto_total


def movimientos(db, producto):
    return db.execute(
        select(MovimientoInventario.tipo, MovimientoInventario.cantidad)
        .where(MovimientoInventario.producto_id == producto.id)
        .order_by(MovimientoInventario.id)
    ).all()


@pytest.fixture
def pan(crear_producto):
    return crear_producto(nombre="Pan", stock=0, precio=1000)


def test_cantidad_mal_contada_en_factura_pagada(db, cajero, usuario, proveedor, pan):  # noqa: F811
    """Anoté 12 y eran 10, y ya estaba pagada."""
    factura = comprar(db, usuario, proveedor, [(pan, 12, 500)])
    FacturaService.marcar_pagada(db, factura.id, usuario.id)
    lineas = lineas_de(db, factura)
    lineas[0]["cantidad"] = 10
    corregir(db, cajero, factura, lineas)

    assert pan.stock == 10
    assert saldos(db, pan) == [10]
    assert montos(factura) == (5000, 950, 0, 5950)
    assert factura.estado == "pagada"
    assert movimientos(db, pan) == [("entrada", 12), ("salida", 2)]
    cambio, quien = FacturaRepository.listar_cambios(db, factura.id)[0]
    assert quien == cajero.nombre
    assert "Pan: cantidad de 12 a 10" in cambio.detalle
    assert "Total de $7.140 a $5.950" in cambio.detalle


def test_no_baja_de_lo_que_ya_se_vendio(
    db, usuario, proveedor, caja_abierta, pan  # noqa: F811
):
    factura = comprar(db, usuario, proveedor, [(pan, 10, 500)])
    vender(db, usuario, [(pan, 4)])
    lineas = lineas_de(db, factura)

    lineas[0]["cantidad"] = 3
    with pytest.raises(ValueError, match="ya se vendieron 4"):
        corregir(db, usuario, factura, lineas)
    db.rollback()
    db.refresh(pan)
    assert (pan.stock, saldos(db, pan), factura.monto_neto) == (6, [6], 5000)

    lineas[0]["cantidad"] = 4
    corregir(db, usuario, factura, lineas)
    assert (pan.stock, saldos(db, pan), factura.monto_neto) == (0, [0], 2000)


def test_si_ya_se_ajusto_el_inventario_no_descuenta_dos_veces(
    db, usuario, proveedor, caja_abierta, pan  # noqa: F811
):
    """Anoté 100 y eran 10: primero ajusté el stock y después corrijo la factura."""
    factura = comprar(db, usuario, proveedor, [(pan, 100, 500)])
    InventarioService.registrar_movimiento(db, pan.id, "ajuste", 10, usuario.id)
    vender(db, usuario, [(pan, 4)])
    lineas = lineas_de(db, factura)
    lineas[0]["cantidad"] = 10
    corregir(db, usuario, factura, lineas)
    assert (pan.stock, saldos(db, pan), factura.monto_neto) == (6, [6], 5000)


def test_quitar_una_linea_con_merma_saca_solo_lo_que_queda(
    db, usuario, proveedor, crear_producto, pan  # noqa: F811
):
    leche = crear_producto(nombre="Leche", stock=0)
    factura = comprar(db, usuario, proveedor, [(pan, 10, 500), (leche, 1, 100)])
    InventarioService.registrar_movimiento(db, pan.id, "salida", 1, usuario.id)
    corregir(db, usuario, factura, lineas_de(db, factura)[1:])
    assert (pan.stock, saldos(db, pan), leche.stock) == (0, [0], 1)


def test_costo_corregido_llega_a_las_ventas(
    db, usuario, proveedor, caja_abierta, pan  # noqa: F811
):
    """La venta sacó 2 de este lote y 1 de otro: solo cambia lo de este."""
    factura = comprar(db, usuario, proveedor, [(pan, 2, 5000)])
    comprar(db, usuario, proveedor, [(pan, 5, 700)], numero_factura="101",
            fecha_emision=date(2026, 9, 2))
    venta = vender(db, usuario, [(pan, 3)])
    assert costo(db, venta) == [10700]

    lineas = lineas_de(db, factura)
    lineas[0]["costo_unitario"] = 500
    corregir(db, usuario, factura, lineas)
    db.expire_all()
    assert costo(db, venta) == [1700]
    consumos = VentaRepository.listar_consumos(db, venta.id)
    assert sorted(c.costo_unitario for c in consumos) == [500, 700]
    assert (venta.total, pan.stock) == (3000, 4)

    VentaService.anular_venta(db, venta.id, usuario.id, "Error de prueba")
    assert (pan.stock, saldos(db, pan)) == (7, [2, 5])


def test_cambiar_el_producto_de_una_linea(db, usuario, proveedor, crear_producto, pan):  # noqa: F811
    """Era leche y anoté pan: el pan sale y la leche entra."""
    leche = crear_producto(nombre="Leche", stock=1)
    factura = comprar(db, usuario, proveedor, [(pan, 6, 500)])
    corregir(db, usuario, factura, [
        {"producto_id": leche.id, "cantidad": 6, "costo_unitario": 800}
    ])
    assert (pan.stock, leche.stock) == (0, 7)
    assert (saldos(db, pan), saldos(db, leche)) == ([0], [6])
    assert factura.monto_neto == 4800
    assert len(lineas_de(db, factura)) == 1
    assert FacturaRepository.contar_lineas(db)[factura.id] == 1
    assert list(FacturaRepository.ultimo_costo_con_iva(db)) == [leche.id]

    FacturaService.anular_factura(db, factura.id, usuario.id)
    assert (pan.stock, leche.stock) == (0, 1)


def test_total_impreso_distinto_queda_como_ajuste(db, usuario, proveedor, pan):  # noqa: F811
    factura = comprar(db, usuario, proveedor, [(pan, 10, 1000)], total_impreso=12500)
    assert montos(factura) == (10000, 1900, 600, 12500)
    assert FacturaService.obtener_resumen(db)["total_facturado"] == 12500

    corregir(db, usuario, factura, total_impreso=11899)
    assert montos(factura) == (10000, 1900, -1, 11899)
    corregir(db, usuario, factura, total_impreso=None)
    assert montos(factura) == (10000, 1900, 0, 11900)
    with pytest.raises(ValueError, match="muy lejos"):
        corregir(db, usuario, factura, total_impreso=119000)


def test_corregir_encabezado_e_iva(db, usuario, proveedor, pan):  # noqa: F811
    comprar(db, usuario, proveedor, [(pan, 1, 100)], numero_factura="200")
    factura = comprar(db, usuario, proveedor, [(pan, 10, 1000)])
    FacturaService.marcar_pagada(db, factura.id, usuario.id)
    with pytest.raises(ValueError, match="Ya ingresaste"):
        corregir(db, usuario, factura, numero_factura="00.200")
    corregir(db, usuario, factura, numero_factura="0105", porcentaje_iva=0,
             estado="pendiente", fecha_vencimiento=date(2026, 9, 30))
    assert (factura.numero_factura, factura.estado) == ("105", "pendiente")
    assert montos(factura) == (10000, 0, 0, 10000)
    assert FacturaService.porcentaje_iva(factura) == 0
    assert pan.stock == 11
    with pytest.raises(ValueError, match="vencimiento"):
        corregir(db, usuario, factura, fecha_vencimiento=date(2026, 1, 1))


def test_rechaza_anulada_sin_cambios_y_edicion_cruzada(db, usuario, proveedor, pan):  # noqa: F811
    factura = comprar(db, usuario, proveedor, [(pan, 10, 1000)])
    visto = FacturaRepository.ultimo_cambio(db, factura.id)
    with pytest.raises(ValueError, match="No hay cambios"):
        corregir(db, usuario, factura, ultimo_cambio=visto)
    corregir(db, usuario, factura, numero_factura="101", ultimo_cambio=visto)
    with pytest.raises(ValueError, match="Otra persona"):
        corregir(db, usuario, factura, numero_factura="102", ultimo_cambio=visto)
    ajena = lineas_de(db, factura)
    ajena[0]["detalle_id"] += 999
    with pytest.raises(ValueError, match="no corresponde"):
        corregir(db, usuario, factura, ajena)
    FacturaService.anular_factura(db, factura.id, usuario.id)
    with pytest.raises(ValueError, match="anulada"):
        corregir(db, usuario, factura, lineas=[
            {"producto_id": pan.id, "cantidad": 1, "costo_unitario": 1}])


def test_cajero_ingresa_corrige_paga_y_anula(db, cliente_cajero, proveedor, pan):  # noqa: F811
    datos = {
        "proveedor_id": proveedor.id, "numero_factura": "500", "rut_empresa": "1-9",
        "fecha_emision": "2026-09-01",
        "lineas_json": json.dumps([{"producto_id": pan.id, "cantidad": 5, "costo_unitario": 100}]),
    }
    assert "mensaje=" in cliente_cajero.post("/facturas/crear", data=datos).headers["location"]
    factura = FacturaService.buscar_duplicada(db, proveedor.id, "500")
    detalle = cliente_cajero.get(f"/facturas/{factura.id}/detalle").json()
    assert (detalle["porcentaje_iva"], detalle["cambios"][0]["detalle"]) == (19, "Registrada por $595")
    parametros = {"proveedor_id": proveedor.id, "numero_factura": "500"}
    assert cliente_cajero.get("/facturas/duplicada", params=parametros).json()["duplicada"]
    parametros["factura_id"] = factura.id
    assert not cliente_cajero.get("/facturas/duplicada", params=parametros).json()["duplicada"]

    linea = detalle["lineas"][0]
    datos |= {
        "lineas_json": json.dumps([{**linea, "cantidad": 8}]),
        "total_impreso": "$1.000", "ultimo_cambio": detalle["ultimo_cambio"],
    }
    respuesta = cliente_cajero.post(f"/facturas/{factura.id}/modificar", data=datos)
    assert "corregida" in respuesta.headers["location"]
    db.expire_all()
    assert (pan.stock, factura.monto_total, factura.ajuste) == (8, 1000, 48)
    datos["total_impreso"] = "mil"
    respuesta = cliente_cajero.post(f"/facturas/{factura.id}/modificar", data=datos)
    assert "entero+de+pesos" in respuesta.headers["location"]

    cliente_cajero.post(f"/facturas/{factura.id}/marcar-pagada")
    cliente_cajero.post(f"/facturas/{factura.id}/anular")
    db.expire_all()
    assert (pan.stock, factura.estado) == (0, "anulada")
    pagina = cliente_cajero.get("/facturas").text
    assert "/proveedores/crear" not in pagina
