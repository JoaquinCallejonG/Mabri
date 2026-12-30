"""Redondeo (M-27), historial de cierres (M-29), motivo (M-30) y avisos (M-37)."""

import json

import pytest

from app.core.fechas import hoy
from app.models import CajaMovimiento
from app.repositories.factura_repository import FacturaRepository
from app.services.avisos_service import AvisosService
from app.services.caja_service import CajaService
from app.services.dashboard_service import DashboardService
from app.services.venta_service import VentaService, redondear_efectivo
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401
from tests.test_movimientos_y_cierre import aviso, esperado, retirar
from tests.test_ventas_caja import contar, vender

# --- M-27 -------------------------------------------------------------


@pytest.mark.parametrize(
    ("total", "cobrado"),
    [(1680, 1680), (1681, 1680), (1684, 1680), (1685, 1680), (1686, 1690), (1689, 1690), (1999, 2000)],
)
def test_de_1_a_5_baja_y_de_6_a_9_sube(total, cobrado):
    assert redondear_efectivo(total) == cobrado


def test_efectivo_se_cobra_redondeado_y_la_caja_cuadra(
    db, usuario, caja_abierta, crear_producto
):
    venta = vender(db, usuario, [(crear_producto(precio=1684), 1)], monto_recibido=1680)

    assert (venta.subtotal, venta.redondeo, venta.total) == (1684, -4, 1680)
    assert db.query(CajaMovimiento).one().monto == 1680
    resumen = CajaService.obtener_resumen_turno(db, caja_abierta)
    assert (resumen["total_efectivo"], resumen["redondeo"]) == (1680, -4)
    assert DashboardService.resumir_dia(db, hoy())["total_ventas"] == 1680
    _, diferencia = CajaService.cerrar_caja(db, 21680, usuario.id)
    assert diferencia == 0


def test_redondeo_hacia_arriba_exige_lo_que_se_cobra(
    db, usuario, caja_abierta, crear_producto
):
    producto = crear_producto(precio=1686)
    with pytest.raises(ValueError, match="insuficiente"):
        vender(db, usuario, [(producto, 1)], monto_recibido=1686)
    db.rollback()
    assert vender(db, usuario, [(producto, 1)], monto_recibido=1690).redondeo == 4


@pytest.mark.parametrize("metodo", ["debito", "credito", "transferencia"])
def test_sin_efectivo_se_cobra_exacto(db, usuario, caja_abierta, crear_producto, metodo):
    venta = vender(db, usuario, [(crear_producto(precio=1684), 1)], metodo_pago=metodo)
    assert (venta.redondeo, venta.total) == (0, 1684)


def test_se_redondea_el_total_y_no_cada_producto(db, usuario, caja_abierta, crear_producto):
    venta = vender(db, usuario, [(crear_producto(precio=1684), 1), (crear_producto(precio=1684), 1)])
    assert venta.total == 3370  # 3.368


def test_al_anular_se_devuelve_lo_cobrado(db, usuario, caja_abierta, crear_producto):
    venta = vender(db, usuario, [(crear_producto(precio=1684), 1)])
    VentaService.anular_venta(db, venta.id, usuario.id, "Se arrepintió")
    assert esperado(db, caja_abierta) == 20000
    assert sum(m.monto for m in db.query(CajaMovimiento)) == 0


def test_la_pantalla_manda_el_total_ya_redondeado(
    cliente_autenticado, caja_abierta, crear_producto
):
    producto = crear_producto(precio=1684)
    datos = {
        "productos_json": json.dumps([{"producto_id": producto.id, "cantidad": 1}]),
        "metodo_pago": "efectivo",
        "monto_recibido": 2000,
    }
    rechazo = cliente_autenticado.post("/caja/ventas", data={**datos, "total": 1684})
    assert "No se cobró nada" in aviso(rechazo)["error"]
    venta = cliente_autenticado.post("/caja/ventas", data={**datos, "total": 1680})
    assert "Vuelto: $320" in aviso(venta)["mensaje"]


# --- M-30 -------------------------------------------------------------


@pytest.mark.parametrize("motivo", [None, "", "   "])
def test_sin_motivo_no_se_anula(db, usuario, caja_abierta, crear_producto, motivo):
    producto = crear_producto(stock=10)
    venta = vender(db, usuario, [(producto, 1)])
    with pytest.raises(ValueError, match="motivo"):
        VentaService.anular_venta(db, venta.id, usuario.id, motivo)
    db.rollback()
    assert (venta.estado, producto.stock) == ("completada", 9)
    assert contar(db, CajaMovimiento) == 1


def test_el_motivo_queda_y_se_ve(cliente_autenticado, db, usuario, caja_abierta, crear_producto):
    venta = vender(db, usuario, [(crear_producto(), 1)])
    ruta = f"/caja/ventas/{venta.id}/anular"
    assert "motivo" in aviso(cliente_autenticado.post(ruta))["error"]
    cliente_autenticado.post(ruta, data={"motivo": " Producto <vencido> "})
    assert venta.motivo_anulacion == "Producto <vencido>"
    assert "Producto &lt;vencido&gt;" in cliente_autenticado.get("/caja").text


# --- M-29 -------------------------------------------------------------


def test_un_cierre_se_vuelve_a_ver_completo(
    cliente_autenticado, db, usuario, caja_abierta, crear_producto
):
    pan = crear_producto(nombre="Pan amasado", precio=1000)
    vender(db, usuario, [(pan, 3)])
    anulada = vender(db, usuario, [(pan, 1)])
    VentaService.anular_venta(db, anulada.id, usuario.id, "Se cobró dos veces")
    retirar(db, usuario, 5000)
    CajaService.cerrar_caja(db, 17500, usuario.id, "Vuelto mal dado")

    fila = CajaService.listar_cierres(db)["cierres"][0]
    assert fila["sesion"].monto_esperado == 18000
    assert (fila["sesion"].diferencia, fila["retiros"], fila["anulaciones"]) == (-500, 5000, 1)
    lista = cliente_autenticado.get("/caja/cierres").text
    assert "Faltaron $500" in lista and "Vuelto mal dado" in lista

    detalle = cliente_autenticado.get(f"/caja/cierres/{caja_abierta.id}").text
    for texto in ("Se cobró dos veces", "Panadero", "Pan amasado", "$18.000", "$17.500"):
        assert texto in detalle
    assert "data-anular-venta" not in detalle


def test_anular_despues_no_cambia_el_cierre_y_la_suma_se_explica(
    cliente_autenticado, db, usuario, caja_abierta, crear_producto
):
    pan = crear_producto(precio=3000)
    con_efectivo = vender(db, usuario, [(pan, 1)])
    con_tarjeta = vender(db, usuario, [(pan, 1)], metodo_pago="debito")
    CajaService.cerrar_caja(db, 23000, usuario.id)
    otra = CajaService.abrir_caja(db, "noche", 23000, usuario.id)
    for venta in (con_efectivo, con_tarjeta):
        VentaService.anular_venta(db, venta.id, usuario.id, "Devolución")

    cierre = CajaService.obtener_cierre(db, caja_abierta.id)
    assert cierre["sesion"].monto_esperado == 23000
    assert cierre["anulado_despues"] == {"efectivo": 3000, "debito": 3000}
    detalle = cliente_autenticado.get(f"/caja/cierres/{caja_abierta.id}").text
    assert "Anulado después del cierre (Débito)" in detalle
    assert cierre["resumen"]["efectivo_esperado"] + 3000 == 23000
    assert cierre["anulaciones"] == []

    CajaService.cerrar_caja(db, 20000, usuario.id)
    anulaciones = CajaService.obtener_cierre(db, otra.id)["anulaciones"]
    assert [a["de_otro_turno"] for a in anulaciones] == [True, True]
    assert "Era de otro turno" in cliente_autenticado.get(f"/caja/cierres/{otra.id}").text


def test_los_cierres_se_ven_por_paginas(db, usuario, monkeypatch):
    monkeypatch.setattr("app.services.caja_service.CIERRES_POR_PAGINA", 2)
    ids = []
    for _ in range(3):
        ids.append(CajaService.abrir_caja(db, "tarde", 0, usuario.id).id)
        CajaService.cerrar_caja(db, 0, usuario.id)
    primera = CajaService.listar_cierres(db)
    assert [c["sesion"].id for c in primera["cierres"]] == [ids[2], ids[1]]
    segunda = CajaService.listar_cierres(db, primera["siguiente"])
    assert [c["sesion"].id for c in segunda["cierres"]] == [ids[0]]
    assert segunda["siguiente"] is None


def test_cierre_antiguo_sin_datos_no_da_error(cliente_autenticado, db, usuario, caja_abierta):
    CajaService.cerrar_caja(db, 20000, usuario.id)
    caja_abierta.monto_esperado = caja_abierta.diferencia = caja_abierta.efectivo_contado = None
    caja_abierta.usuario_cierre_id = caja_abierta.fecha_cierre = None
    db.commit()
    for ruta in ("/caja", "/caja/cierres", f"/caja/cierres/{caja_abierta.id}"):
        assert cliente_autenticado.get(ruta).status_code == 200


def test_un_turno_abierto_o_inexistente_no_es_un_cierre(cliente_autenticado, caja_abierta):
    for numero in (caja_abierta.id, 999999):
        respuesta = cliente_autenticado.get(f"/caja/cierres/{numero}")
        assert "no existe" in aviso(respuesta)["error"]


def test_cajero_no_ve_cierres(cliente_cajero):
    for ruta in ("/caja/cierres", "/caja/cierres/1"):
        assert "administrador" in aviso(cliente_cajero.get(ruta))["error"]
    assert "/caja/cierres" not in cliente_cajero.get("/caja").text


# --- M-37 -------------------------------------------------------------


def titulos(db, es_administrador=True):
    return [a["titulo"] for a in AvisosService.listar(db, es_administrador)]


@pytest.mark.parametrize(("inicial", "texto"), [(15000, "$5.000 menos"), (21000, "$1.000 más")])
def test_abrir_con_otro_monto_avisa_al_dueno(db, usuario, caja_abierta, inicial, texto):
    CajaService.cerrar_caja(db, 20000, usuario.id)
    CajaService.abrir_caja(db, "noche", inicial, usuario.id)
    assert [t for t in titulos(db) if "último cierre" in t] == [
        f"La caja abrió con {texto} que el último cierre"
    ]
    assert not [t for t in titulos(db, es_administrador=False) if "último cierre" in t]


def test_abrir_con_lo_mismo_o_por_primera_vez_no_avisa(db, usuario, caja_abierta):
    assert not [t for t in titulos(db) if "último cierre" in t]
    CajaService.cerrar_caja(db, 20000, usuario.id)
    CajaService.abrir_caja(db, "noche", 20000, usuario.id)
    assert not [t for t in titulos(db) if "último cierre" in t]


def test_retiro_repetido_pide_confirmar(db, usuario, caja_abierta):
    retirar(db, usuario, 5000)
    with pytest.raises(ValueError, match=r"Ya hay un retiro igual.*\$5.000, Panadero"):
        retirar(db, usuario, 5000, descripcion=" panadero ")
    db.rollback()
    assert esperado(db, caja_abierta) == 15000
    retirar(db, usuario, 5000, repetir=True)
    assert esperado(db, caja_abierta) == 10000


def test_no_es_repetido_si_cambia_algo_o_el_turno(db, usuario, caja_abierta):
    retirar(db, usuario, 5000)
    retirar(db, usuario, 4000)
    retirar(db, usuario, 5000, descripcion="Verdulero")
    retirar(db, usuario, 5000, tipo="INGRESO", categoria="otro")
    CajaService.cerrar_caja(db, 11000, usuario.id)
    CajaService.abrir_caja(db, "noche", 11000, usuario.id)
    retirar(db, usuario, 5000)


def test_factura_conoce_el_ultimo_costo(
    db, usuario, proveedor, cliente_autenticado, crear_producto  # noqa: F811
):
    comprado = crear_producto(costo_unitario=800)
    crear_producto(costo_unitario=650)
    comprar(db, usuario, proveedor, [(comprado, 10, 1000)])
    assert FacturaRepository.ultimo_costo(db) == {comprado.id: 1000}
    pagina = cliente_autenticado.get("/facturas").text
    assert '"ultimo_costo": 1000' in pagina and '"ultimo_costo": 650' in pagina
