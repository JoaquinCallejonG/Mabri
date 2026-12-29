"""Bodegas: reparten el stock, nunca lo cambian."""

from datetime import date

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, select, text

from app.models import MovimientoBodega, MovimientoInventario
from app.repositories.bodega_repository import BodegaRepository
from app.services.bodega_service import BodegaService
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from tests.test_corregir_facturas import corregir, lineas_de
from tests.test_facturas_proveedores import comprar, proveedor  # noqa: F401
from tests.test_ventas_caja import vender


@pytest.fixture
def patio(db):
    return BodegaService.guardar(db, "Patio", "Al fondo")


def hay(db, bodega, producto):
    return BodegaRepository.existencias(db).get((bodega.id, producto.id), 0)


def test_mover_no_cambia_el_stock(db, cajero, patio, crear_producto):
    pan = crear_producto(stock=10)
    altillo = BodegaService.guardar(db, "Altillo")
    BodegaService.mover(db, pan.id, 7, None, patio.id, cajero.id, "Llegó harto")
    BodegaService.mover(db, pan.id, 3, patio.id, altillo.id, cajero.id)
    BodegaService.mover(db, pan.id, 1, altillo.id, None, cajero.id)
    assert (pan.stock, hay(db, patio, pan), hay(db, altillo, pan)) == (10, 4, 2)
    assert db.scalars(select(MovimientoInventario)).all() == []
    filas = db.scalars(select(MovimientoBodega).order_by(MovimientoBodega.id)).all()
    assert [(f.tipo_movimiento, f.origen, f.cantidad) for f in filas] == [
        ("entrada", "manual", 7), ("salida", "traslado", 3),
        ("entrada", "traslado", 3), ("salida", "manual", 1),
    ]
    assert filas[2].referencia_id == filas[1].id
    assert filas[0].descripcion == f"De la sala de ventas a Patio · Llegó harto · {cajero.nombre}"


def test_no_se_mueve_mas_de_lo_que_hay(db, usuario, patio, crear_producto):
    pan = crear_producto(stock=5)
    BodegaService.mover(db, pan.id, 4, None, patio.id, usuario.id)
    for cantidad, desde, hacia in ((2, None, patio.id), (5, patio.id, None), (0, None, patio.id),
                                   (1, None, None), (1, None, 999999)):
        with pytest.raises(ValueError):
            BodegaService.mover(db, pan.id, cantidad, desde, hacia, usuario.id)
    assert hay(db, patio, pan) == 4


def test_vender_mas_que_la_sala_saca_de_la_bodega(
    db, usuario, caja_abierta, patio, crear_producto
):
    pan = crear_producto(stock=10)
    BodegaService.mover(db, pan.id, 8, None, patio.id, usuario.id)
    vender(db, usuario, [(pan, 2)])
    assert hay(db, patio, pan) == 8
    vender(db, usuario, [(pan, 3)])
    assert (pan.stock, hay(db, patio, pan)) == (5, 5)
    InventarioService.registrar_movimiento(db, pan.id, "ajuste", 0, usuario.id)
    assert hay(db, patio, pan) == 0


def test_factura_a_bodega_corregida_y_anulada(
    db, usuario, proveedor, patio, crear_producto  # noqa: F811
):
    pan = crear_producto(stock=10)
    factura = comprar(db, usuario, proveedor, [(pan, 6, 500)], bodega_id=patio.id)
    assert (pan.stock, hay(db, patio, pan)) == (16, 6)
    for cantidad in (9, 5):
        lineas = lineas_de(db, factura)
        lineas[0]["cantidad"] = cantidad
        corregir(db, usuario, factura, lineas)
        assert (pan.stock, hay(db, patio, pan)) == (10 + cantidad, cantidad)
    BodegaService.mover(db, pan.id, 2, patio.id, None, usuario.id)
    FacturaService.anular_factura(db, factura.id, usuario.id)
    assert (pan.stock, hay(db, patio, pan)) == (10, 0)


def test_desactivar_y_nombres(db, usuario, patio, crear_producto):
    pan = crear_producto(stock=5)
    with pytest.raises(ValueError, match="Ya existe"):
        BodegaService.guardar(db, " patio ")
    BodegaService.mover(db, pan.id, 5, None, patio.id, usuario.id)
    with pytest.raises(ValueError, match="todavía tiene"):
        BodegaService.cambiar_estado(db, patio.id, False)
    BodegaService.mover(db, pan.id, 5, patio.id, None, usuario.id)
    BodegaService.cambiar_estado(db, patio.id, False)
    with pytest.raises(ValueError, match="desactivada"):
        BodegaService.mover(db, pan.id, 1, None, patio.id, usuario.id)


def test_pantalla_y_permisos(db, cliente_cajero, patio, crear_producto):
    pan = crear_producto(nombre="Pan amasado", stock=10)
    respuesta = cliente_cajero.post(
        "/bodegas/mover", data={"producto_id": pan.id, "cantidad": 4, "hacia": patio.id}
    )
    assert "mensaje=" in respuesta.headers["location"]
    pagina = cliente_cajero.get("/bodegas").text
    assert "Pan amasado" in pagina and "/bodegas/guardar" not in pagina
    for ruta, datos in (("/bodegas/guardar", {"nombre": "Otra"}),
                        (f"/bodegas/{patio.id}/estado", {"activa": "false"})):
        respuesta = cliente_cajero.post(ruta, data=datos)
        assert respuesta.headers["location"].startswith("/dashboard?error=")


def test_migracion_conserva_las_tablas_hechas_a_mano(db):
    """La base de Joaquín ya tenía bodegas: se adaptan, no se crean de nuevo."""
    import importlib.util
    from pathlib import Path

    archivo = next(Path("alembic/versions").glob("c4d5e6f7a8b9*.py"))
    spec = importlib.util.spec_from_file_location("migracion", archivo)
    migracion = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migracion)

    conexion = db.connection()
    conexion.execute(text("""
        ALTER TABLE facturas_compra DROP COLUMN ajuste;
        DROP TABLE factura_cambios, movimientos_bodega, bodegas;
        CREATE TABLE bodegas (id serial PRIMARY KEY, nombre varchar(150) NOT NULL,
            ubicacion varchar(250), descripcion text,
            estado varchar(30) NOT NULL DEFAULT 'activo',
            created_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE movimientos_bodega (id serial PRIMARY KEY,
            producto_id int NOT NULL, bodega_id int NOT NULL,
            tipo_movimiento varchar(30) NOT NULL, cantidad int NOT NULL,
            origen varchar(50), referencia_id int, descripcion text,
            created_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO bodegas (nombre, created_at) VALUES ('Antigua', '2026-08-01 10:00');
    """))
    with Operations.context(MigrationContext.configure(conexion)):
        migracion.upgrade()

    fila = conexion.execute(text("SELECT nombre, created_at FROM bodegas")).one()
    assert fila.nombre == "Antigua"
    assert (fila.created_at.date(), fila.created_at.hour) == (date(2026, 8, 1), 10)
    base = inspect(conexion)
    assert len(base.get_foreign_keys("movimientos_bodega")) == 2
    assert len(base.get_indexes("movimientos_bodega")) == 2


def test_corregir_no_llena_una_bodega_desactivada(
    db, usuario, proveedor, patio, crear_producto  # noqa: F811
):
    pan = crear_producto(stock=0)
    factura = comprar(db, usuario, proveedor, [(pan, 6, 500)], bodega_id=patio.id)
    BodegaService.mover(db, pan.id, 6, patio.id, None, usuario.id)
    BodegaService.cambiar_estado(db, patio.id, False)
    lineas = lineas_de(db, factura)
    lineas[0]["cantidad"] = 9
    corregir(db, usuario, factura, lineas)
    assert (pan.stock, hay(db, patio, pan)) == (9, 0)
