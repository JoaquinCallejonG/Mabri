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