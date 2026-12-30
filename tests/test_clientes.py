"""M-15: clientes, siempre opcionales en la venta."""

import pytest

from app.services.cliente_service import ClienteService
from app.services.venta_service import VentaService
from tests.test_movimientos_y_cierre import vender


def test_crear_editar_y_desactivar(db, cliente_autenticado):
    cliente_autenticado.post("/clientes/crear", data={"nombre": " Rosa ", "rut": "123456785"})
    (rosa,) = ClienteService.listar_activos(db)
    assert (rosa.nombre, rosa.rut) == ("Rosa", "12.345.678-5")

    cliente_autenticado.post(f"/clientes/{rosa.id}/editar", data={"nombre": "Rosa P.", "telefono": "9"})
    assert (rosa.nombre, rosa.telefono, rosa.rut) == ("Rosa P.", "9", None)

    cliente_autenticado.post(f"/clientes/{rosa.id}/desactivar")
    assert ClienteService.listar_activos(db) == []
    assert "Rosa P." in cliente_autenticado.get("/clientes").text
    cliente_autenticado.post(f"/clientes/{rosa.id}/reactivar")
    assert ClienteService.listar_activos(db) == [rosa]


@pytest.mark.parametrize("datos", [{"nombre": " "}, {"nombre": "Ana", "rut": "1-1"}, {"nombre": "A" * 121}])
def test_datos_incorrectos_se_rechazan(db, datos):
    with pytest.raises(ValueError):
        ClienteService.guardar(db, **datos)
    assert ClienteService.listar_activos(db) == []


def test_rut_no_se_repite_pero_sin_rut_si(db):
    ClienteService.guardar(db, "Rosa", "12.345.678-5")
    with pytest.raises(ValueError, match="ya es de Rosa"):
        ClienteService.guardar(db, "Otra", "123456785")
    ClienteService.guardar(db, "Ana")
    ClienteService.guardar(db, "Eva")
    assert len(ClienteService.listar_activos(db)) == 3


def test_se_vende_sin_elegir_cliente(db, usuario, caja_abierta, crear_producto):
    venta = vender(db, usuario, [(crear_producto(), 1)])
    assert venta.cliente_id is None


def test_total_del_cliente_no_suma_anuladas(db, usuario, caja_abierta, crear_producto):
    pan = crear_producto(precio=1000, stock=20)
    rosa = ClienteService.guardar(db, "Rosa")
    vender(db, usuario, [(pan, 2)], cliente_id=rosa.id)
    vender(db, usuario, [(pan, 5)], cliente_id=rosa.id)
    anulada = vender(db, usuario, [(pan, 7)], cliente_id=rosa.id)
    vender(db, usuario, [(pan, 1)])
    VentaService.anular_venta(db, anulada.id, usuario.id, "Error de prueba")

    ficha = ClienteService.obtener_ficha(db, rosa.id)
    assert (ficha["compras"], ficha["anuladas"], ficha["total"], ficha["promedio"]) == (2, 1, 7000, 3500)
    (fila,) = ClienteService.listar_con_compras(db)
    assert (fila["compras"], fila["total"]) == (2, 7000)


def test_no_se_vende_a_cliente_desactivado(db, usuario, caja_abierta, crear_producto):
    pan = crear_producto(stock=10)
    rosa = ClienteService.guardar(db, "Rosa")
    ClienteService.cambiar_estado(db, rosa.id, activo=False)
    for cliente_id in (rosa.id, 999_999):
        with pytest.raises(ValueError, match="cliente elegido"):
            vender(db, usuario, [(pan, 1)], cliente_id=cliente_id)
        db.rollback()
    assert pan.stock == 10
