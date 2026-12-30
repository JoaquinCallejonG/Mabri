"""M-12, M-21 y avisos: lo que se muestra coincide con lo que pasó."""

from datetime import datetime, timedelta

import pytest

from app.core.fechas import ZONA, hoy, limites_del_dia
from app.models import FacturaCompra, Producto
from app.services.avisos_service import AvisosService
from app.services.caja_service import CajaService
from app.services.cliente_service import ClienteService
from app.services.dashboard_service import DashboardService
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService
from app.services.proveedor_service import ProveedorService
from app.services.venta_service import VentaService
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401
from tests.test_movimientos_y_cierre import vender


def titulos(db, administrador=True):
    return [aviso["titulo"] for aviso in AvisosService.listar(db, administrador)]


def test_dia_sin_ventas_muestra_cero(db, cliente_autenticado):
    assert DashboardService.resumir_dia(db, hoy()) == {
        "total_ventas": 0,
        "cantidad_ventas": 0,
        "productos_vendidos": 0,
        "ticket_promedio": 0,
        "medios_de_pago": {"efectivo": 0, "debito": 0, "credito": 0, "transferencia": 0},
    }
    assert "Hoy no hay ventas" in cliente_autenticado.get("/dashboard").text


def test_resumen_del_dia_sin_anuladas(db, usuario, caja_abierta, crear_producto):
    pan = crear_producto(precio=1000, stock=50)
    vender(db, usuario, [(pan, 3)])
    vender(db, usuario, [(pan, 4)], metodo_pago="debito")
    anulada = vender(db, usuario, [(pan, 9)], metodo_pago="debito")
    VentaService.anular_venta(db, anulada.id, usuario.id, "Error de prueba")

    assert DashboardService.resumir_dia(db, hoy()) == {
        "total_ventas": 7000,
        "cantidad_ventas": 2,
        "productos_vendidos": 7,
        "ticket_promedio": 3500,
        "medios_de_pago": {"efectivo": 3000, "debito": 4000, "credito": 0, "transferencia": 0},
    }


def test_el_dia_es_el_de_chile(db, usuario, caja_abierta, crear_producto):
    pan = crear_producto(precio=1000, stock=50)
    desde, hasta = limites_del_dia(hoy())
    momentos = [desde - timedelta(seconds=1), desde, hasta - timedelta(seconds=1), hasta]
    for momento in momentos:
        vender(db, usuario, [(pan, 1)]).fecha_venta = momento
    db.commit()
    assert DashboardService.resumir_dia(db, hoy())["cantidad_ventas"] == 2


def test_stock_bajo_y_agotado_se_cuentan_igual_en_todas_partes(
    db, cliente_autenticado, crear_producto, monkeypatch
):
    crear_producto(nombre="Agotado", stock=0, stock_minimo=5)
    crear_producto(nombre="Bajo", stock=5, stock_minimo=5)
    crear_producto(nombre="Normal", stock=6, stock_minimo=5)

    from app import templates_config

    vistos = {}
    original = templates_config.templates.TemplateResponse

    def capturar(*args, **kwargs):
        vistos[kwargs["name"]] = kwargs["context"]
        return original(*args, **kwargs)

    monkeypatch.setattr(templates_config.templates, "TemplateResponse", capturar)
    for ruta in ("/productos", "/inventario", "/dashboard"):
        assert cliente_autenticado.get(ruta).status_code == 200

    for resumen in (
        vistos["productos/index.html"]["resumen"],
        vistos["inventario/index.html"]["resumen"],
        vistos["dashboard/index.html"]["stock"],
    ):
        assert (resumen["stock_bajo"], resumen["sin_stock"], resumen["unidades"]) == (1, 1, 11)
    assert titulos(db) == ["1 producto sin stock", "1 producto con stock bajo"]


def test_sin_problemas_no_hay_avisos(db, caja_abierta, crear_producto):
    crear_producto(stock=10)
    assert titulos(db) == []


def test_avisa_caja_abierta_desde_ayer(db, caja_abierta):
    caja_abierta.fecha_apertura = datetime.now(ZONA) - timedelta(days=1)
    db.commit()
    assert titulos(db, administrador=False) == ["La caja sigue abierta desde otro día"]


@pytest.mark.parametrize(
    ("dias", "esperado"),
    [(-1, ["1 factura vencida"]), (0, ["1 factura por vencer"]), (7, ["1 factura por vencer"]), (8, [])],
)
def test_avisa_facturas_hasta_pagarlas(
    db, usuario, proveedor, crear_producto, dias, esperado  # noqa: F811
):
    ProveedorService.modificar_proveedor(db, proveedor.id, telefono="1", direccion="Calle")
    factura = comprar(
        db, usuario, proveedor, [(crear_producto(precio=5000), 1, 1000)],
        fecha_vencimiento=hoy() + timedelta(days=dias),
    )
    assert titulos(db) == esperado
    FacturaService.marcar_pagada(db, factura.id, usuario.id)
    assert titulos(db) == []


def test_avisa_si_se_vende_bajo_el_costo(db, usuario, proveedor, crear_producto):  # noqa: F811
    ProveedorService.modificar_proveedor(db, proveedor.id, telefono="1", direccion="Calle")
    # 1.000 + 19% de IVA = 1.190
    justo = crear_producto(nombre="Justo", precio=1190)
    perdida = crear_producto(nombre="Pérdida", precio=1189)
    comprar(db, usuario, proveedor, [(justo, 1, 1000), (perdida, 1, 1000)])
    (aviso,) = AvisosService.listar(db, True)
    assert aviso["titulo"] == "1 producto se vende bajo su costo"
    assert "Pérdida (cuesta $1.190, se vende a $1.189)" in aviso["detalle"]


def test_cajero_no_recibe_avisos_de_compras(db, cliente_cajero, proveedor, crear_producto):  # noqa: F811
    crear_producto(stock=0, precio=0)
    avisos = cliente_cajero.get("/avisos").json()["avisos"]
    assert [a["titulo"] for a in avisos] == ["1 producto sin stock"]
    assert "1 proveedor por revisar" in titulos(db)


def test_un_dia_completo_cuadra_en_todos_los_modulos(db, usuario, proveedor):  # noqa: F811
    """
    Producto nuevo, compra, ventas con y sin cliente, anulación, merma y
    retiro. Los números están calculados a mano.
    """
    pan = ProductoService.crear_producto(
        db, "Pan", "", "Panadería", 1000, 50, stock=10, stock_minimo=5, usuario_id=usuario.id
    )
    assert pan.precio == 1500
    factura = comprar(db, usuario, proveedor, [(pan, 20, 1100)])  # 22.000 + 4.180
    segunda = comprar(db, usuario, proveedor, [(pan, 1, 1000)], numero_factura="101")
    FacturaService.anular_factura(db, segunda.id, usuario.id)

    CajaService.abrir_caja(db, "mañana", 20000, usuario.id)
    rosa = ClienteService.guardar(db, "Rosa")
    vender(db, usuario, [(pan, 4)], cliente_id=rosa.id)                          # 6.000 efectivo
    vender(db, usuario, [(pan, 8)], metodo_pago="debito", cliente_id=rosa.id)    # 12.000
    vender(db, usuario, [(pan, 2)], metodo_pago="transferencia", descuento=500)  # 2.500
    anulada = vender(db, usuario, [(pan, 3)], cliente_id=rosa.id)                # 4.500, se anula
    VentaService.anular_venta(db, anulada.id, usuario.id, "Error de prueba")
    InventarioService.registrar_movimiento(db, pan.id, "salida", 1, usuario.id, "Merma")
    CajaService.registrar_movimiento(db, "RETIRO", 5000, "proveedor", "Panadero", usuario.id)

    # Stock: 10 + 20 - 14 vendidas - 1 merma
    assert pan.stock == 15
    movimientos = InventarioService.listar_movimientos_de_producto(db, pan.id)
    assert sum(m.stock_nuevo - m.stock_anterior for m in movimientos) == 15

    dia = DashboardService.resumir_dia(db, hoy())
    caja = DashboardService.resumir_caja(db)
    ficha = ClienteService.obtener_ficha(db, rosa.id)

    assert dia["total_ventas"] == caja["total_ventas"] == 20500
    assert dia["cantidad_ventas"] == caja["cantidad_ventas"] == 3
    assert dia["productos_vendidos"] == 14
    assert dia["medios_de_pago"] == {
        "efectivo": 6000, "debito": 12000, "credito": 0, "transferencia": 2500,
    }
    assert sum(dia["medios_de_pago"].values()) == 20500
    assert caja["efectivo_esperado"] == 21000  # 20.000 + 6.000 - 5.000
    assert ficha["total"] == 18000             # todo menos la venta sin cliente

    # Costo: 10 iniciales a 1.000 y 4 de la factura a 1.100
    ventas = VentaService.listar_turno(db, caja["sesion"].id)
    assert sum(v["costo"] for v in ventas if v["estado"] == "completada") == 14400

    assert FacturaService.obtener_resumen(db)["total_facturado"] == factura.monto_total == 26180
    _, diferencia = CajaService.cerrar_caja(db, 21000, usuario.id)
    assert diferencia == 0


def test_total_de_proveedores_coincide_con_facturas(
    db, usuario, cliente_autenticado, proveedor, crear_producto  # noqa: F811
):
    """También al desactivar un proveedor."""
    pan = crear_producto()
    otro = ProveedorService.crear_proveedor(db, "12.345.678-5", "Panadería")
    comprar(db, usuario, proveedor, [(pan, 1, 1000)])
    comprar(db, usuario, otro, [(pan, 1, 2000)])
    ProveedorService.desactivar_proveedor(db, otro.id)
    assert db.query(FacturaCompra).count() == 2 and db.query(Producto).count() == 1
    assert "$3.570" in cliente_autenticado.get("/proveedores").text
    assert "$3.570" in cliente_autenticado.get("/facturas").text
