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
    assert producto.stock == 10
    assert not db.scalars(select(MovimientoInventario)).all()


def test_producto_sin_codigo_no_se_informa_como_duplicado(cliente_autenticado):
    respuesta = cliente_autenticado.post(
        "/productos/crear", data={"nombre": "Pan a granel"}
    )
    assert "mensaje=Pan+a+granel+creado" in respuesta.headers["location"]


def test_stock_inicial_deja_movimiento(db, usuario):
    producto = ProductoService.crear_producto(
        db, "Bebida", "TEST-INI", "Bebidas", 800, 35, stock=10, usuario_id=usuario.id
    )
    movimiento = db.scalars(select(MovimientoInventario)).one()
    assert producto.stock == 10
    assert (movimiento.tipo, movimiento.stock_anterior, movimiento.stock_nuevo) == (
        "entrada", 0, 10,
    )


def test_varios_productos_sin_codigo_conviven(db):
    for nombre in ("Pan", "Huevos"):
        ProductoService.crear_producto(db, nombre, "  ", "", 100, 50)
    productos = ProductoService.listar_activos(db)
    assert [(p.nombre, p.codigo_barras) for p in productos] == [
        ("Huevos", None), ("Pan", None),
    ]


def test_codigo_repetido_se_rechaza_y_dice_de_quien_es(db, crear_producto):
    crear_producto(nombre="Leche", codigo_barras="780")
    pan = crear_producto(nombre="Pan", codigo_barras="781")
    with pytest.raises(ValueError, match="ya lo usa Leche"):
        ProductoService.crear_producto(db, "Otra", " 780 ", "", 100, 50)
    with pytest.raises(ValueError, match="ya lo usa Leche"):
        ProductoService.modificar_producto(db, pan.id, codigo_barras="780")
    assert pan.codigo_barras == "781"


def test_desactivar_libera_el_codigo(db, crear_producto):
    viejo = crear_producto(codigo_barras="780")
    ProductoService.desactivar_producto(db, viejo.id)
    nuevo = ProductoService.crear_producto(db, "Nuevo", "780", "", 100, 50)
    assert nuevo.codigo_barras == "780"


@pytest.mark.parametrize(
    "datos",
    [
        {"nombre": "  "},
        {"costo_unitario": -1},
        {"costo_unitario": 7800000000001},
        {"porcentaje_ganancia": -5},
        {"porcentaje_ganancia": float("nan")},
        {"stock": -1},
        {"stock_minimo": -1},
    ],
)
def test_producto_con_datos_absurdos_se_rechaza(db, usuario, datos):
    base = dict(
        nombre="Pan", codigo_barras="", categoria="", costo_unitario=100,
        porcentaje_ganancia=50, usuario_id=usuario.id,
    )
    with pytest.raises(ValueError):
        ProductoService.crear_producto(db, **{**base, **datos})
    db.rollback()
    assert ProductoService.listar_activos(db) == []


def test_movimientos_conservan_el_nombre_de_un_producto_eliminado(
    db, usuario, cliente_autenticado, crear_producto
):
    producto = crear_producto(nombre="Galletas viejas")
    InventarioService.registrar_movimiento(db, producto.id, "salida", 1, usuario.id)
    ProductoService.desactivar_producto(db, producto.id)
    assert "Galletas viejas" in cliente_autenticado.get("/inventario").text


def test_inventario_muestra_el_resultado(cliente_autenticado):
    """Antes el movimiento se registraba o fallaba sin decir nada."""
    pagina = cliente_autenticado.get("/inventario?error=Stock insuficiente").text
    assert "Stock insuficiente" in pagina
