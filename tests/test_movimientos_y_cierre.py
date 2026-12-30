"""Ingresos y retiros (M-10), cierre (M-08) e historial del turno (M-09)."""

from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import func, select

from app.models import CajaMovimiento, Venta
from app.services.caja_service import CajaService
from app.services.venta_service import VentaService
from tests.test_ventas_caja import vender


def retirar(db, usuario, monto, **extra):
    datos = {
        "tipo": "RETIRO",
        "categoria": "proveedor",
        "descripcion": "Panadero",
    }
    datos.update(extra)
    return CajaService.registrar_movimiento(
        db, monto=monto, usuario_id=usuario.id, **datos
    )


def esperado(db, sesion):
    return CajaService.obtener_resumen_turno(db, sesion)["efectivo_esperado"]


def aviso(respuesta) -> dict:
    assert respuesta.status_code == 303
    consulta = parse_qs(urlsplit(respuesta.headers["location"]).query)
    return {clave: valores[0] for clave, valores in consulta.items()}


# --- M-10 -------------------------------------------------------------


def test_pagar_al_panadero_baja_el_efectivo_esperado(
    db, usuario, caja_abierta, crear_producto
):
    vender(db, usuario, [(crear_producto(precio=10000), 1)])

    movimiento = retirar(db, usuario, 5000)

    assert esperado(db, caja_abierta) == 25000
    assert (movimiento.tipo_movimiento, movimiento.monto) == ("RETIRO", -5000)
    assert (movimiento.origen, movimiento.descripcion) == ("proveedor", "Panadero")
    assert movimiento.usuario_id == usuario.id
    assert movimiento.caja_sesion_id == caja_abierta.id
    # Un retiro no cambia lo vendido.
    assert CajaService.obtener_resumen_turno(db, caja_abierta)["total_ventas"] == 10000


def test_ingreso_sube_el_efectivo_esperado(db, usuario, caja_abierta):
    retirar(db, usuario, 7000, tipo="INGRESO", categoria="sencillo", descripcion="Monedas")
    assert esperado(db, caja_abierta) == 27000


def test_no_se_retira_mas_efectivo_del_que_hay(
    db, usuario, caja_abierta, crear_producto
):
    # Lo vendido con tarjeta no está en el cajón.
    vender(db, usuario, [(crear_producto(precio=9000), 1)], metodo_pago="debito")

    with pytest.raises(ValueError, match=r"Solo hay \$20.000"):
        retirar(db, usuario, 20001)
    db.rollback()

    retirar(db, usuario, 20000)
    assert esperado(db, caja_abierta) == 0


@pytest.mark.parametrize(
    ("extra", "mensaje"),
    [
        ({"monto": 0}, "mayor a cero"),
        ({"monto": -500}, "mayor a cero"),
        ({"tipo": "INGRESO", "categoria": "otro", "monto": 100_000_001}, "100.000.000"),
        ({"descripcion": "   "}, "a quién o para qué"),
        ({"categoria": "inventada"}, "motivo"),
        ({"tipo": "VENTA"}, "ingreso o retiro"),
    ],
)
def test_movimiento_invalido_no_deja_rastro(db, usuario, caja_abierta, extra, mensaje):
    datos = {"monto": 1000}
    datos.update(extra)
    with pytest.raises(ValueError, match=mensaje):
        retirar(db, usuario, **datos)
    assert db.scalar(select(func.count()).select_from(CajaMovimiento)) == 0


def test_no_hay_retiros_sin_caja_abierta(db, usuario):
    with pytest.raises(ValueError, match="caja abierta"):
        retirar(db, usuario, 1000)


def test_retiro_desde_la_pantalla(db, cliente_autenticado, caja_abierta):
    respuesta = cliente_autenticado.post(
        "/caja/movimientos",
        data={
            "tipo": "RETIRO",
            "monto": 5000,
            "categoria": "proveedor",
            "descripcion": "Panadero & hijo #1",
        },
    )
    assert "Retiro" in aviso(respuesta)["mensaje"]
    pagina = cliente_autenticado.get("/caja").text
    assert "Panadero &amp; hijo #1" in pagina
    assert "$15.000" in pagina


# --- M-08 -------------------------------------------------------------


def test_los_medios_de_pago_suman_el_total(db, usuario, caja_abierta, crear_producto):
    producto = crear_producto(precio=1000, stock=20)
    for metodo, cantidad in [
        ("efectivo", 1), ("debito", 2), ("credito", 3), ("transferencia", 4),
    ]:
        vender(db, usuario, [(producto, cantidad)], metodo_pago=metodo)

    resumen = CajaService.obtener_resumen_turno(db, caja_abierta)

    assert [
        resumen[f"total_{m}"] for m in ("efectivo", "debito", "credito", "transferencia")
    ] == [1000, 2000, 3000, 4000]
    assert resumen["total_ventas"] == 10000
    assert resumen["efectivo_esperado"] == 21000


@pytest.mark.parametrize("motivo", [None, "", "   "])
def test_con_diferencia_y_sin_motivo_no_cierra(db, usuario, caja_abierta, motivo):
    with pytest.raises(ValueError, match=r"Faltan \$1.000"):
        CajaService.cerrar_caja(db, 19000, usuario.id, observacion=motivo)
    db.rollback()
    assert CajaService.obtener_sesion_abierta(db) is not None


def test_si_cuadra_cierra_sin_motivo(db, usuario, caja_abierta):
    retirar(db, usuario, 5000)
    sesion, diferencia = CajaService.cerrar_caja(db, 15000, usuario.id)
    assert (sesion.estado, sesion.monto_esperado, diferencia) == ("cerrada", 15000, 0)


def test_diferencia_con_motivo_queda_guardada(db, usuario, caja_abierta):
    sesion, diferencia = CajaService.cerrar_caja(
        db, 21000, usuario.id, observacion=" Vuelto mal dado "
    )
    assert (diferencia, sesion.observacion) == (1000, "Vuelto mal dado")


def test_aviso_de_cierre_llega_completo(db, cliente_autenticado, caja_abierta):
    respuesta = cliente_autenticado.post(
        "/caja/cerrar", data={"monto_cierre": 21000, "observacion": "Sobró"}
    )
    assert "sobran $1.000" in aviso(respuesta)["mensaje"]


# --- M-09 -------------------------------------------------------------


def cambiar_de_turno(db, usuario, contado):
    CajaService.cerrar_caja(db, contado, usuario.id)
    return CajaService.abrir_caja(db, "noche", 5000, usuario.id)


def test_historial_muestra_solo_el_turno_y_marca_anuladas(
    db, usuario, cliente_autenticado, caja_abierta, crear_producto
):
    pan = crear_producto(nombre="Pan amasado", precio=1000)
    vieja = vender(db, usuario, [(pan, 1)])
    nueva_caja = cambiar_de_turno(db, usuario, 21000)
    vigente = vender(db, usuario, [(pan, 2)])
    anulada = vender(db, usuario, [(pan, 3)])
    VentaService.anular_venta(db, anulada.id, usuario.id, "Error de prueba")

    filas = VentaService.listar_turno(db, nueva_caja.id)

    assert [(f["numero_boleta"], f["estado"]) for f in filas] == [
        (anulada.numero_boleta, "anulada"),
        (vigente.numero_boleta, "completada"),
    ]
    assert filas[1]["lineas"][0]["nombre"] == "Pan amasado"
    assert filas[1]["lineas"][0]["cantidad"] == 2

    pagina = cliente_autenticado.get("/caja").text
    assert f'data-anular-venta="{vigente.id}"' in pagina
    assert f'data-anular-venta="{anulada.id}"' not in pagina
    assert f'data-anular-venta="{vieja.id}"' not in pagina


def test_se_encuentra_una_boleta_de_otro_turno(
    db, usuario, cliente_autenticado, caja_abierta, crear_producto
):
    vieja = vender(db, usuario, [(crear_producto(), 1)])
    cambiar_de_turno(db, usuario, 21000)

    pagina = cliente_autenticado.get(f"/caja?boleta={vieja.numero_boleta}").text
    assert f'data-anular-venta="{vieja.id}"' in pagina
    assert "No existe la boleta" in cliente_autenticado.get("/caja?boleta=99999999").text
    assert cliente_autenticado.get("/caja?boleta=abc").status_code == 200


def test_anular_venta_de_turno_cerrado_sale_de_la_caja_actual(
    db, usuario, caja_abierta, crear_producto
):
    producto = crear_producto(precio=3000, stock=10)
    vieja = vender(db, usuario, [(producto, 1)])
    nueva_caja = cambiar_de_turno(db, usuario, 23000)

    VentaService.anular_venta(db, vieja.id, usuario.id, "Error de prueba")

    assert producto.stock == 10
    assert esperado(db, nueva_caja) == 2000
    # El cierre ya firmado no cambia.
    assert (caja_abierta.monto_esperado, caja_abierta.diferencia) == (23000, 0)


def test_anular_venta_con_tarjeta_no_saca_efectivo(
    db, usuario, caja_abierta, crear_producto
):
    vieja = vender(db, usuario, [(crear_producto(), 1)], metodo_pago="debito")
    nueva_caja = cambiar_de_turno(db, usuario, 20000)
    VentaService.anular_venta(db, vieja.id, usuario.id, "Error de prueba")
    assert esperado(db, nueva_caja) == 5000


def test_no_se_anula_sin_caja_abierta(db, usuario, caja_abierta, crear_producto):
    venta = vender(db, usuario, [(crear_producto(), 1)])
    CajaService.cerrar_caja(db, 21000, usuario.id)
    with pytest.raises(ValueError, match="caja abierta"):
        VentaService.anular_venta(db, venta.id, usuario.id, "Error de prueba")


def test_no_se_devuelve_efectivo_que_ya_no_esta(
    db, usuario, caja_abierta, crear_producto
):
    venta = vender(db, usuario, [(crear_producto(precio=1000), 1)])
    retirar(db, usuario, 20500)
    with pytest.raises(ValueError, match=r"Solo hay \$500"):
        VentaService.anular_venta(db, venta.id, usuario.id, "Error de prueba")
    db.rollback()
    assert db.scalar(select(Venta.estado)) == "completada"


def test_monto_recibido_absurdo_se_rechaza(db, usuario, caja_abierta, crear_producto):
    """Pasa si el lector de códigos escribe en el campo del dinero."""
    with pytest.raises(ValueError, match="100.000.000"):
        vender(db, usuario, [(crear_producto(), 1)], monto_recibido=7802900001234)
