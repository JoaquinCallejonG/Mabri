"""
Dos personas a la vez (M-05). Necesita dos conexiones reales, así que
guarda datos de verdad en la base _test y los borra al terminar.
"""

import threading
import time

import pytest
from sqlalchemy import delete, func, select

from app.core.security import crear_password_hash
from app.database import SessionLocal
from app.models import (
    CajaMovimiento,
    CajaSesion,
    MovimientoInventario,
    Producto,
    Usuario,
    Venta,
    VentaConsumo,
    VentaDetalle,
)
from app.services.caja_service import CajaService
from app.services.venta_service import VentaService


@pytest.fixture
def almacen(esquema):
    with SessionLocal() as db:
        usuario = Usuario(
            nombre="Simultánea",
            nombre_usuario="prueba_simultanea",
            password_hash=crear_password_hash("clave-de-prueba"),
            rol="cajero",
        )
        producto = Producto(
            nombre="Última unidad", codigo_barras="SIMULTANEA-1", categoria="Pruebas",
            costo_unitario=500, precio=1000, stock=1,
        )
        db.add_all([usuario, producto])
        db.commit()
        ids = usuario.id, producto.id
    try:
        yield ids
    finally:
        usuario_id, producto_id = ids
        with SessionLocal() as db:
            ventas = select(Venta.id).where(Venta.usuario_id == usuario_id)
            detalles = select(VentaDetalle.id).where(VentaDetalle.venta_id.in_(ventas))
            sesiones = select(CajaSesion.id).where(
                CajaSesion.usuario_apertura_id == usuario_id
            )
            for sentencia in (
                delete(VentaConsumo).where(VentaConsumo.venta_detalle_id.in_(detalles)),
                delete(VentaDetalle).where(VentaDetalle.venta_id.in_(ventas)),
                delete(CajaMovimiento).where(CajaMovimiento.caja_sesion_id.in_(sesiones)),
                delete(MovimientoInventario).where(
                    MovimientoInventario.producto_id == producto_id
                ),
                delete(Venta).where(Venta.usuario_id == usuario_id),
                delete(CajaSesion).where(CajaSesion.usuario_apertura_id == usuario_id),
                delete(Producto).where(Producto.id == producto_id),
                delete(Usuario).where(Usuario.id == usuario_id),
            ):
                db.execute(sentencia, execution_options={"synchronize_session": False})
            db.commit()


def a_la_vez(primera, segunda):
    """
    La segunda parte cuando la primera ya escribió pero aún no confirma:
    justo el momento en que antes se colaban las dos.
    """
    por_confirmar = threading.Event()
    resultados = {}

    def correr(nombre, operacion):
        with SessionLocal() as db:
            if nombre == "primera":
                confirmar = db.commit

                def commit_lento():
                    db.flush()
                    por_confirmar.set()
                    time.sleep(0.6)
                    confirmar()

                db.commit = commit_lento
            else:
                por_confirmar.wait(5)
            try:
                operacion(db)
                resultados[nombre] = "ok"
            except ValueError as error:
                db.rollback()
                resultados[nombre] = str(error)

    hilos = [
        threading.Thread(target=correr, args=par)
        for par in (("primera", primera), ("segunda", segunda))
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(15)
    return resultados


def test_dos_ventas_no_se_llevan_la_misma_ultima_unidad(almacen):
    usuario_id, producto_id = almacen
    with SessionLocal() as db:
        CajaService.abrir_caja(db, "noche", 0, usuario_id)

    def vender(db):
        VentaService.crear_venta(
            db, [{"producto_id": producto_id, "cantidad": 1}], "debito", usuario_id
        )

    resultados = a_la_vez(vender, vender)

    assert resultados["primera"] == "ok"
    assert "Stock insuficiente" in resultados["segunda"]
    with SessionLocal() as db:
        assert db.get(Producto, producto_id).stock == 0
        assert db.scalar(
            select(func.count()).select_from(Venta).where(Venta.usuario_id == usuario_id)
        ) == 1


def test_dos_aperturas_dejan_una_sola_caja(almacen):
    usuario_id, _ = almacen

    def abrir(db):
        CajaService.abrir_caja(db, "noche", 0, usuario_id)

    resultados = a_la_vez(abrir, abrir)

    assert resultados["primera"] == "ok"
    assert "Ya existe una caja abierta" in resultados["segunda"]
    with SessionLocal() as db:
        assert db.scalar(
            select(func.count())
            .select_from(CajaSesion)
            .where(CajaSesion.usuario_apertura_id == usuario_id)
        ) == 1


def test_no_se_vende_en_una_caja_que_se_esta_cerrando(almacen):
    usuario_id, producto_id = almacen
    with SessionLocal() as db:
        CajaService.abrir_caja(db, "noche", 0, usuario_id)

    resultados = a_la_vez(
        lambda db: CajaService.cerrar_caja(db, 0, usuario_id),
        lambda db: VentaService.crear_venta(
            db, [{"producto_id": producto_id, "cantidad": 1}], "debito", usuario_id
        ),
    )

    assert resultados["primera"] == "ok"
    assert "caja abierta" in resultados["segunda"]
