from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.producto import Producto

class ProductoRepository:
    @staticmethod
    def obtener_por_id(db: Session, producto_id: int) -> Producto | None:
        return db.get(Producto, producto_id)

    @staticmethod
    def bloquear(db: Session, producto_ids) -> dict[int, Producto]:
        """
        Reserva los productos hasta el commit: otra venta, compra o ajuste
        del mismo producto espera su turno y lee el stock ya actualizado.
        Siempre en orden de id, para que dos ventas no se esperen entre sí.
        """
        db.flush()  # no perder cambios pendientes al releer
        sentencia = (
            select(Producto)
            .where(Producto.id.in_(set(producto_ids)))
            .order_by(Producto.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return {producto.id: producto for producto in db.scalars(sentencia)}

    @staticmethod
    def listar_activos(db: Session) -> list[Producto]:
        sentencia = (
            select(Producto).where(Producto.activo).order_by(Producto.nombre, Producto.id)
        )
        return list(db.scalars(sentencia).all())

    @staticmethod
    def por_ids(db: Session, producto_ids) -> dict[int, Producto]:
        """También los desactivados: su historia conserva el nombre."""
        sentencia = select(Producto).where(Producto.id.in_(set(producto_ids)))
        return {producto.id: producto for producto in db.scalars(sentencia)}

    @staticmethod
    def buscar_activo_por_codigo(db: Session, codigo: str) -> Producto | None:
        return db.scalar(
            select(Producto).where(Producto.codigo_barras == codigo, Producto.activo)
        )

    @staticmethod
    def actualizar(db: Session, producto: Producto) -> Producto:
        db.commit()
        db.refresh(producto)
        return producto

    @staticmethod
    def desactivar(db: Session, producto: Producto) -> Producto:
        producto.activo = False
        db.commit()
        db.refresh(producto)
        return producto