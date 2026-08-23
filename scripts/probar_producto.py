# scripts/probar_producto.py
from app.database import SessionLocal
from app.services.producto_service import ProductoService

db = SessionLocal()

try:
    print("== Crear ==")
    p = ProductoService.crear_producto(
        db, nombre="Coca-Cola 1.5L", codigo_barras="7800000000001",
        categoria="Bebidas", costo_unitario=800, porcentaje_ganancia=35,
    )
    print(f"Creado: id={p.id}, precio={p.precio}")

    print("== Modificar ==")
    p = ProductoService.modificar_producto(db, p.id, porcentaje_ganancia=40)
    print(f"Actualizado: precio recalculado={p.precio}")

    print("== Desactivar ==")
    p = ProductoService.desactivar_producto(db, p.id)
    print(f"Desactivado: activo={p.activo}")

finally:
    db.close()