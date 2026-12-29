"""
Script de prueba manual para Facturas + FIFO, mismo espíritu que
scripts/probar_producto.py y scripts/probar_inventario.py.

Antes de correrlo:
1. Aplica la migración de factura_detalles (ver alembic/versions/).
2. Asegúrate de tener al menos un proveedor y un producto reales en
   tu base (créalos por la app o edítalos abajo).

Ejecuta con: python scripts/probar_factura.py
"""

from app.database import SessionLocal
from app.repositories.producto_repository import ProductoRepository
from app.repositories.proveedor_repository import ProveedorRepository
from app.services.factura_service import FacturaService
from app.services.proveedor_service import ProveedorService

from datetime import date


def main() -> None:
    db = SessionLocal()

    try:
        # 1. Asegura un proveedor de prueba.
        proveedor = ProveedorRepository.buscar_por_rut(db, "76.000.000-0")
        if proveedor is None:
            proveedor = ProveedorService.crear_proveedor(
                db,
                rut="76.000.000-0",
                nombre="Proveedor de prueba",
                telefono="+56900000000",
            )
        print("Proveedor:", proveedor.id, proveedor.nombre)

        # 2. Usa el primer producto activo que encuentres (ajusta si
        #    quieres probar con uno específico).
        productos = ProductoRepository.listar_activos(db)
        if not productos:
            print("No hay productos activos — crea al menos uno antes de probar.")
            return

        producto = productos[0]
        stock_antes = producto.stock
        print(f"Producto de prueba: {producto.nombre} (stock antes: {stock_antes})")

        # 3. Registra una factura con una línea para ese producto.
        factura = FacturaService.crear_factura(
            db,
            proveedor_id=proveedor.id,
            numero_factura="TEST-0001",
            rut_empresa="77.111.111-1",
            fecha_emision=date.today(),
            detalles=[
                {"producto_id": producto.id, "cantidad": 10, "costo_unitario": 1500},
            ],
            usuario_id=1,  # ajusta al id de un usuario real de tu base
        )

        print("Factura creada:", factura.id, "estado:", factura.estado)
        print("Neto:", factura.monto_neto, "IVA:", factura.iva, "Total:", factura.monto_total)

        producto_actualizado = ProductoRepository.obtener_por_id(db, producto.id)
        print(f"Stock después de la factura: {producto_actualizado.stock} (antes: {stock_antes})")

        assert producto_actualizado.stock == stock_antes + 10, "El stock no subió lo esperado."

        # 4. Prueba la anulación (reversa completa del stock).
        FacturaService.anular_factura(db, factura.id, usuario_id=1)
        producto_tras_anular = ProductoRepository.obtener_por_id(db, producto.id)
        print(f"Stock tras anular: {producto_tras_anular.stock} (debería volver a {stock_antes})")

        assert producto_tras_anular.stock == stock_antes, "La reversa de stock no cuadró."

        print("\nOK: crear_factura() sumó el stock y anular_factura() lo revirtió correctamente.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
