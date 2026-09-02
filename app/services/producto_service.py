from sqlalchemy.orm import Session
from app.models.producto import Producto
from app.repositories.producto_repository import ProductoRepository

class ProductoService:
    @staticmethod
    def _calcular_precio(costo_unitario: int, porcentaje_ganancia) -> int:
        return round(costo_unitario * (1 + float(porcentaje_ganancia) / 100))

    @staticmethod
    def listar_activos(db: Session) -> list[Producto]:
        return ProductoRepository.listar_activos(db)

    @staticmethod
    def obtener_por_id(db: Session, producto_id: int) -> Producto | None:
        return ProductoRepository.obtener_por_id(db, producto_id)

    @staticmethod
    def crear_producto(db: Session, nombre, codigo_barras, categoria,
                        costo_unitario, porcentaje_ganancia, stock=0,
                        stock_minimo=0, descripcion=None) -> Producto:
        precio = ProductoService._calcular_precio(costo_unitario, porcentaje_ganancia)
        producto = Producto(
            nombre=nombre, codigo_barras=codigo_barras, categoria=categoria,
            costo_unitario=costo_unitario, porcentaje_ganancia=porcentaje_ganancia,
            precio=precio, stock=stock, stock_minimo=stock_minimo,
            descripcion=descripcion,
        )
        return ProductoRepository.crear(db, producto)

    @staticmethod
    def modificar_producto(db: Session, producto_id: int, **cambios) -> Producto:
        producto = ProductoRepository.obtener_por_id(db, producto_id)
        if producto is None:
            raise ValueError("Producto no encontrado")
        for campo, valor in cambios.items():
            setattr(producto, campo, valor)
        if "costo_unitario" in cambios or "porcentaje_ganancia" in cambios:
            producto.precio = ProductoService._calcular_precio(
                producto.costo_unitario, producto.porcentaje_ganancia
            )
        return ProductoRepository.actualizar(db, producto)

    @staticmethod
    def desactivar_producto(db: Session, producto_id: int) -> Producto:
        producto = ProductoRepository.obtener_por_id(db, producto_id)
        if producto is None:
            raise ValueError("Producto no encontrado")
        return ProductoRepository.desactivar(db, producto)