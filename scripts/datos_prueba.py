"""
Datos de prueba para recorrer Mabri, y cómo sacarlos antes de publicar.

    python -m scripts.datos_prueba crear
    python -m scripts.datos_prueba anular

Todo lleva "PRUEBA" en el nombre y pasa por los mismos services que usa la
pantalla. `anular` no borra: anula las ventas y la factura, deja el stock en
cero y desactiva el producto, el proveedor y el cliente.
"""

import sys
from datetime import timedelta

from sqlalchemy import select

from app.config import get_settings
from app.core.fechas import hoy
from app.database import SessionLocal
from app.models import (
    Cliente,
    FacturaCompra,
    Producto,
    Proveedor,
    Usuario,
    Venta,
    VentaDetalle,
)
from app.services.caja_service import CajaService, pesos
from app.services.cliente_service import ClienteService
from app.services.factura_service import FacturaService
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService
from app.services.proveedor_service import ProveedorService
from app.services.venta_service import VentaService

MARCA = "PRUEBA%"
RUT = "11.111.111-1"


def crear(db, usuario_id: int) -> None:
    if db.scalar(select(Producto).where(Producto.nombre.like(MARCA), Producto.activo)):
        raise ValueError("Ya hay datos de prueba. Usa primero: anular")

    proveedor = db.scalar(select(Proveedor).where(Proveedor.nombre.like(MARCA)))
    if proveedor is None:
        proveedor = ProveedorService.crear_proveedor(db, RUT, "PRUEBA Distribuidora")
    elif proveedor.estado != "activo":
        ProveedorService.reactivar_proveedor(db, proveedor.id)

    cliente = ClienteService.guardar(db, "PRUEBA Rosa")
    producto = ProductoService.crear_producto(
        db, "PRUEBA Galletas", "", "Pruebas", 1000, 50,
        stock=10, stock_minimo=5, usuario_id=usuario_id,
    )
    FacturaService.crear_factura(
        db,
        proveedor_id=proveedor.id,
        numero_factura=f"{hoy():%y%m%d}",
        rut_empresa=RUT,
        fecha_emision=hoy(),
        fecha_vencimiento=hoy() + timedelta(days=5),
        detalles=[{"producto_id": producto.id, "cantidad": 20, "costo_unitario": 1100}],
        usuario_id=usuario_id,
    )

    if CajaService.obtener_sesion_abierta(db) is None:
        CajaService.abrir_caja(db, "prueba", 20000, usuario_id)

    for cantidad, medio, con_cliente in (
        (4, "efectivo", True),
        (8, "debito", True),
        (2, "transferencia", False),
    ):
        venta = VentaService.crear_venta(
            db,
            items=[{"producto_id": producto.id, "cantidad": cantidad}],
            metodo_pago=medio,
            usuario_id=usuario_id,
            monto_recibido=10000 if medio == "efectivo" else None,
            cliente_id=cliente.id if con_cliente else None,
        )
        print(f"Venta de {cantidad} por {pesos(venta.total)} ({medio})")

    print(f"Stock: 10 + 20 - 14 = {producto.stock}")
    print("Suman $21.000 en Dashboard y Caja, y $18.000 en la ficha de PRUEBA Rosa.")


def anular(db, usuario_id: int) -> None:
    productos = db.scalars(select(Producto).where(Producto.nombre.like(MARCA))).all()
    ids = [producto.id for producto in productos]
    ventas = db.scalars(
        select(Venta.id)
        .where(
            Venta.estado == "completada",
            Venta.id.in_(
                select(VentaDetalle.venta_id).where(VentaDetalle.producto_id.in_(ids))
            ),
        )
    ).all()
    for venta_id in ventas:
        VentaService.anular_venta(db, venta_id, usuario_id, "Datos de prueba")

    facturas = db.scalars(
        select(FacturaCompra.id)
        .join(Proveedor, Proveedor.id == FacturaCompra.proveedor_id)
        .where(Proveedor.nombre.like(MARCA), FacturaCompra.estado != "anulada")
    ).all()
    for factura_id in facturas:
        FacturaService.anular_factura(db, factura_id, usuario_id)

    for producto in productos:
        if producto.stock:
            InventarioService.registrar_movimiento(
                db, producto.id, "ajuste", 0, usuario_id, "Datos de prueba"
            )
        if producto.activo:
            ProductoService.desactivar_producto(db, producto.id)
    for proveedor in db.scalars(select(Proveedor).where(Proveedor.nombre.like(MARCA))):
        ProveedorService.desactivar_proveedor(db, proveedor.id)
    for cliente in db.scalars(select(Cliente).where(Cliente.nombre.like(MARCA))).all():
        ClienteService.cambiar_estado(db, cliente.id, activo=False)

    print(f"{len(ventas)} ventas y {len(facturas)} facturas de prueba anuladas.")
    print("Si la caja abierta era solo de prueba, ciérrala desde la pantalla Caja.")


def main() -> None:
    acciones = {"crear": crear, "anular": anular}
    if len(sys.argv) != 2 or sys.argv[1] not in acciones:
        sys.exit(__doc__)
    if sys.argv[1] == "crear" and get_settings().is_production:
        sys.exit("No se crean datos de prueba en producción.")

    with SessionLocal() as db:
        usuario = db.scalar(
            select(Usuario)
            .where(Usuario.activo, Usuario.rol == "administrador")
            .order_by(Usuario.id)
        )
        if usuario is None:
            sys.exit("Primero crea un administrador: python -m scripts.create_admin")
        try:
            acciones[sys.argv[1]](db, usuario.id)
        except ValueError as error:
            db.rollback()
            sys.exit(f"No se pudo: {error}")


if __name__ == "__main__":
    main()
