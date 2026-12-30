"""Flujo central: abrir caja, vender, anular y cerrar."""

import pytest
from sqlalchemy import func, select

from app.models import CajaMovimiento, MovimientoInventario, Venta
from app.services.caja_service import CajaService
from app.services.venta_service import VentaService


def vender(db, usuario, lineas, **extra):
    datos = {"metodo_pago": "efectivo", "monto_recibido": 1_000_000}
    datos.update(extra)
    return VentaService.crear_venta(
        db,
        items=[{"producto_id": p.id, "cantidad": c} for p, c in lineas],
        usuario_id=usuario.id,
        **datos,
    )


def contar(db, modelo) -> int:
    return db.scalar(select(func.count()).select_from(modelo))


def test_venta_descuenta_stock_y_registra_todo(
    db, usuario, caja_abierta, crear_producto
):
    pan = crear_producto(precio=1500, stock=10)
    bebida = crear_producto(precio=2000, stock=5)

    venta = vender(db, usuario, [(pan, 2), (bebida, 1)], descuento=500)

    assert (venta.subtotal, venta.total) == (5000, 4500)
    assert venta.numero_boleta is not None
    assert venta.caja_sesion_id == caja_abierta.id
    assert (pan.stock, bebida.stock) == (8, 4)
    assert contar(db, MovimientoInventario) == 2

    movimiento = db.scalar(select(CajaMovimiento))
    assert (movimiento.tipo_movimiento, movimiento.monto) == ("VENTA", 4500)


def test_boletas_son_correlativas(db, usuario, caja_abierta, crear_producto):
    pan = crear_producto()
    primera = vender(db, usuario, [(pan, 1)])
    segunda = vender(db, usuario, [(pan, 1)])
    assert segunda.numero_boleta == primera.numero_boleta + 1


def test_no_se_vende_sin_caja_abierta(db, usuario, crear_producto):
    with pytest.raises(ValueError, match="caja abierta"):
        vender(db, usuario, [(crear_producto(), 1)])


@pytest.mark.parametrize(
    ("cantidad", "extra", "mensaje"),
    [
        (99, {}, "Stock insuficiente"),
        (0, {}, "mayor a 0"),
        (1, {"monto_recibido": 1}, "insuficiente"),
        (1, {"metodo_pago": "cheque"}, "Método de pago"),
        (1, {"descuento": 999_999}, "descuento"),
        (1, {"descuento": -1}, "descuento"),
    ],
)
def test_venta_invalida_no_deja_rastro(
    db, usuario, caja_abierta, crear_producto, cantidad, extra, mensaje
):
    producto = crear_producto(stock=10)

    with pytest.raises(ValueError, match=mensaje):
        vender(db, usuario, [(producto, cantidad)], **extra)
    db.rollback()
    db.refresh(producto)

    assert producto.stock == 10
    assert contar(db, Venta) == 0


def test_producto_repetido_no_supera_el_stock_y_revierte_todo(
    db, usuario, caja_abierta, crear_producto
):
    """Cada línea cabe por separado, pero juntas superan el stock."""
    producto = crear_producto(stock=10)

    with pytest.raises(ValueError, match="Stock insuficiente"):
        vender(db, usuario, [(producto, 6), (producto, 6)])
    db.rollback()
    db.refresh(producto)

    assert producto.stock == 10
    assert contar(db, Venta) == 0
    assert contar(db, MovimientoInventario) == 0


def test_anular_devuelve_stock_y_compensa_caja(
    db, usuario, caja_abierta, crear_producto
):
    producto = crear_producto(stock=10)
    venta = vender(db, usuario, [(producto, 3)])

    VentaService.anular_venta(db, venta.id, usuario.id, motivo="error")

    assert venta.estado == "anulada"
    assert producto.stock == 10
    assert db.scalar(select(func.sum(CajaMovimiento.monto))) == 0

    with pytest.raises(ValueError, match="no puede anularse"):
        VentaService.anular_venta(db, venta.id, usuario.id, "Error de prueba")


def test_no_se_abren_dos_cajas(db, usuario, caja_abierta):
    with pytest.raises(ValueError, match="Ya existe"):
        CajaService.abrir_caja(db, "tarde", 0, usuario.id)


def test_cierre_solo_espera_el_efectivo(
    db, usuario, caja_abierta, crear_producto
):
    producto = crear_producto(precio=1000, stock=10)
    vender(db, usuario, [(producto, 3)])
    vender(db, usuario, [(producto, 2)], metodo_pago="debito")
    anulada = vender(db, usuario, [(producto, 1)])
    VentaService.anular_venta(db, anulada.id, usuario.id, "Error de prueba")

    sesion, diferencia = CajaService.cerrar_caja(
        db, 22500, usuario.id, observacion="Faltó una moneda de 500"
    )

    assert sesion.monto_esperado == 23000
    assert diferencia == sesion.diferencia == -500
    assert sesion.estado == "cerrada"
    assert CajaService.obtener_sesion_abierta(db) is None


CLAVE_COBRO = "0123456789abcdef0123456789abcdef"


def test_un_cobro_reintentado_no_se_guarda_dos_veces(
    db, usuario, caja_abierta, crear_producto
):
    """Se cortó internet al cobrar y el cajero vuelve a apretar el botón."""
    pan = crear_producto(stock=10)
    primera = vender(db, usuario, [(pan, 2)], clave_cobro=CLAVE_COBRO)
    segunda = vender(db, usuario, [(pan, 2)], clave_cobro=CLAVE_COBRO)

    assert segunda.id == primera.id
    assert contar(db, Venta) == 1
    assert contar(db, CajaMovimiento) == 1
    assert pan.stock == 8


def test_cobro_reintentado_con_la_caja_ya_cerrada(
    db, usuario, caja_abierta, crear_producto
):
    venta = vender(
        db, usuario, [(crear_producto(), 1)], metodo_pago="debito", clave_cobro=CLAVE_COBRO
    )
    CajaService.cerrar_caja(db, 20000, usuario.id)
    assert vender(
        db, usuario, [(crear_producto(), 1)], metodo_pago="debito", clave_cobro=CLAVE_COBRO
    ).id == venta.id


def test_si_cambio_el_precio_no_cobra_otro_total(
    db, usuario, caja_abierta, crear_producto
):
    pan = crear_producto(precio=1800)
    with pytest.raises(ValueError, match=r"cambió de \$1.500 a \$1.800"):
        vender(db, usuario, [(pan, 1)], total_mostrado=1500)
    assert contar(db, Venta) == 0


def test_no_se_vende_un_producto_sin_precio(db, usuario, caja_abierta, crear_producto):
    with pytest.raises(ValueError, match="no tiene precio"):
        vender(db, usuario, [(crear_producto(precio=0), 1)])


@pytest.mark.parametrize(
    "items",
    [5, "abc", {"a": 1}, [5], [{"producto_id": 1, "cantidad": 1.9}],
     [{"producto_id": 1, "cantidad": float("inf")}]],
)
def test_carrito_mal_formado_se_rechaza(db, usuario, caja_abierta, items):
    with pytest.raises(ValueError, match="inválido|vacío"):
        VentaService.crear_venta(db, items, "debito", usuario.id)


def test_el_navegador_no_puede_pedir_descuentos(
    db, cliente_cajero, cajero, crear_producto
):
    pan = crear_producto(precio=1500)
    CajaService.abrir_caja(db, "tarde", 0, cajero.id)
    cliente_cajero.post(
        "/caja/ventas",
        data={
            "productos_json": f'[{{"producto_id": {pan.id}, "cantidad": 1}}]',
            "metodo_pago": "debito",
            "descuento": "1500",
        },
    )
    assert db.scalar(select(Venta)).total == 1500


def test_la_pantalla_pregunta_si_el_cobro_quedo(
    db, usuario, cliente_autenticado, caja_abierta, crear_producto
):
    ruta = f"/caja/cobros/{CLAVE_COBRO}"
    assert cliente_autenticado.get(ruta).json() == {"registrada": False}
    vender(db, usuario, [(crear_producto(), 1)], clave_cobro=CLAVE_COBRO)
    assert cliente_autenticado.get(ruta).json()["registrada"] is True
