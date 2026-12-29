"""Stock con trazabilidad y catálogo de productos."""

import pytest
from sqlalchemy import select

from app.models import MovimientoInventario, Producto
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService


@pytest.mark.parametrize(
    ("tipo", "cantidad", "esperado"),
    [("entrada", 5, 15), ("salida", 4, 6), ("ajuste", 7, 7)],
)
def test_movimiento_actualiza_stock_y_deja_historial(
    db, usuario, crear_producto, tipo, cantidad, esperado
):
    producto = crear_producto(stock=10)

    movimiento = InventarioService.registrar_movimiento(
        db, producto.id, tipo, cantidad, usuario.id
    )

    assert producto.stock == esperado
    assert (movimiento.stock_anterior, movimiento.stock_nuevo) == (10, esperado)


@pytest.mark.parametrize(
    ("tipo", "cantidad"), [("salida", 11), ("entrada", -1), ("regalo", 1)]
)
def test_movimiento_invalido_se_rechaza(
    db, usuario, crear_producto, tipo, cantidad
):
    producto = crear_producto(stock=10)
    with pytest.raises(ValueError):
        InventarioService.registrar_movimiento(
            db, producto.id, tipo, cantidad, usuario.id
        )
    assert producto.stock == 10


def test_precio_se_recalcula_desde_el_costo(db):
    producto = ProductoService.crear_producto(
        db, "Bebida", "TEST-PRECIO", "Bebidas", 800, 35
    )
    assert producto.precio == 1080
    ProductoService.modificar_producto(db, producto.id, costo_unitario=1000)
    assert producto.precio == 1350


def test_eliminar_solo_desactiva(db, crear_producto):
    producto = crear_producto()
    ProductoService.desactivar_producto(db, producto.id)
    assert db.get(Producto, producto.id) is not None
    assert producto.id not in {p.id for p in ProductoService.listar_activos(db)}


@pytest.mark.xfail(
    strict=True,
    reason="M-03: editar un producto cambia el stock sin dejar movimiento",
)
def test_editar_producto_no_cambia_stock_sin_movimiento(
    db, cliente_autenticado, crear_producto
):
    producto = crear_producto(stock=10)
    cliente_autenticado.post(
        f"/productos/{producto.id}/editar",
        data={
            "nombre": producto.nombre,
            "codigo_barras": producto.codigo_barras,
            "stock": 500,
        },
    )
    db.refresh(producto)
    movimientos = db.scalars(select(MovimientoInventario)).all()
    assert producto.stock == 10 or movimientos


@pytest.mark.xfail(
    strict=True,
    reason="M-04: sin código de barras el alta falla y culpa a un duplicado",
)
def test_producto_sin_codigo_no_se_informa_como_duplicado(cliente_autenticado):
    respuesta = cliente_autenticado.post(
        "/productos/crear", data={"nombre": "Pan a granel"}
    )
    assert "Ya%20existe" not in respuesta.headers["location"]


def test_inventario_muestra_el_resultado(cliente_autenticado):
    """Antes el movimiento se registraba o fallaba sin decir nada."""
    pagina = cliente_autenticado.get("/inventario?error=Stock insuficiente").text
    assert "Stock insuficiente" in pagina
