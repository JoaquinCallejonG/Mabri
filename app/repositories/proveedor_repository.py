from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.proveedor import Proveedor


class ProveedorRepository:
    """
    Acceso a datos de proveedores. No decide reglas de negocio (eso
    vive en ProveedorService): solo consulta y guarda.
    """

    @staticmethod
    def listar_activos(db: Session) -> list[Proveedor]:
        sentencia = (
            select(Proveedor)
            .where(Proveedor.estado == "activo")
            .order_by(Proveedor.nombre)
        )
        return list(db.scalars(sentencia).all())

    @staticmethod
    def obtener_por_id(db: Session, proveedor_id: int) -> Proveedor | None:
        return db.get(Proveedor, proveedor_id)

    @staticmethod
    def buscar_por_rut(db: Session, rut: str) -> Proveedor | None:
        sentencia = select(Proveedor).where(Proveedor.rut == rut)
        return db.scalar(sentencia)

    @staticmethod
    def crear(db: Session, proveedor: Proveedor) -> Proveedor:
        db.add(proveedor)
        db.commit()
        db.refresh(proveedor)
        return proveedor

    @staticmethod
    def actualizar(db: Session, proveedor: Proveedor) -> Proveedor:
        db.commit()
        db.refresh(proveedor)
        return proveedor

    @staticmethod
    def desactivar(db: Session, proveedor: Proveedor) -> Proveedor:
        proveedor.estado = "inactivo"
        db.commit()
        db.refresh(proveedor)
        return proveedor
