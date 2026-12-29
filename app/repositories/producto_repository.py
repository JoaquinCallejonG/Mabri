from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.producto import Producto

class ProductoRepository:
    @staticmethod
    def crear(db: Session, producto: Producto) -> Producto:
        db.add(producto)
        db.commit()
        db.refresh(producto)
        return producto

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
        return db.scalars(select(Producto).where(Producto.activo == True)).all()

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