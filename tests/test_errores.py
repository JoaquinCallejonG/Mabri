"""Casos de borde: un dato raro termina en un aviso claro, no en un error técnico."""

from datetime import timedelta
from urllib.parse import unquote_plus

import pytest
from sqlalchemy.exc import OperationalError

from app.core.fechas import hoy
from app.services.caja_service import CajaService
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from app.services.proveedor_service import ProveedorService


@pytest.mark.parametrize(
    ("ruta", "datos", "pantalla"),
    [
        ("/caja/abrir", {"turno": "mañana", "monto_inicial": ""}, "/caja"),
        ("/caja/abrir", {"turno": "x" * 40, "monto_inicial": "0"}, "/caja"),
        ("/inventario/movimientos/crear",
         {"producto_id": "99999999999", "tipo": "entrada", "cantidad": "1"}, "/inventario"),
        ("/clientes/crear", {"nombre": "a\x00b"}, "/clientes"),
        ("/bodegas/mover",
         {"producto_id": "1", "cantidad": "1", "hacia": "99999999999"}, "/bodegas"),
    ],
)
def test_dato_imposible_vuelve_con_un_aviso(cliente_autenticado, ruta, datos, pantalla):
    respuesta = cliente_autenticado.post(ruta, data=datos)
    destino = unquote_plus(respuesta.headers["location"])
    assert respuesta.status_code == 303
    assert destino.startswith(f"{pantalla}?error=")


def test_el_aviso_vuelve_a_la_pantalla_de_origen_y_no_a_otro_sitio(
    db, cliente_autenticado
):
    def destino(referer):
        db.rollback()  # aquí todas las peticiones comparten sesión
        return cliente_autenticado.post(
            "/clientes/crear", data={"nombre": "a\x00b"}, headers={"referer": referer}
        ).headers["location"]

    assert destino("http://testserver/clientes/7").startswith("/clientes/7?")
    assert destino("http://malo.cl/clientes/7").startswith("/clientes?")
    assert destino("http://testserver//malo.cl").startswith("/clientes?")


def test_direccion_inexistente_no_muestra_texto_tecnico(cliente_autenticado):
    pagina = cliente_autenticado.get("/clientes/abc", headers={"accept": "text/html"})
    assert pagina.status_code == 404
    assert "no existe en Mabri" in pagina.text


def test_base_caida_avisa_en_espanol(cliente_autenticado, monkeypatch):
    def caida(*_):
        raise OperationalError("SELECT 1", {}, Exception("sin conexión"))

    monkeypatch.setattr(CajaService, "obtener_sesion_abierta", caida)
    pagina = cliente_autenticado.get("/caja", headers={"accept": "text/html"})
    assert pagina.status_code == 503
    assert "base de datos" in pagina.text
    assert "SELECT" not in pagina.text


def test_entrada_de_cero_unidades_se_rechaza(db, usuario, crear_producto):
    pan = crear_producto()
    with pytest.raises(ValueError, match="cuántas unidades"):
        InventarioService.registrar_movimiento(db, pan.id, "entrada", 0, usuario.id)
    InventarioService.registrar_movimiento(db, pan.id, "ajuste", 0, usuario.id)
    assert pan.stock == 0


@pytest.mark.parametrize("dias", [-1820, 0, 30])
def test_fecha_de_factura_razonable_se_acepta(db, usuario, crear_producto, dias):
    assert _facturar(db, usuario, crear_producto(), hoy() + timedelta(days=dias))


@pytest.mark.parametrize("dias", [-700_000, 40, 13_000])
def test_ano_mal_tecleado_en_factura_se_rechaza(db, usuario, crear_producto, dias):
    with pytest.raises(ValueError, match="año"):
        _facturar(db, usuario, crear_producto(), hoy() + timedelta(days=dias))


def _facturar(db, usuario, producto, fecha):
    proveedor = ProveedorService.crear_proveedor(db, "11.111.111-1", "Distribuidora")
    return FacturaService.crear_factura(
        db, proveedor.id, "123", "11.111.111-1", fecha,
        [{"producto_id": producto.id, "cantidad": 1, "costo_unitario": 500}], usuario.id,
    )
