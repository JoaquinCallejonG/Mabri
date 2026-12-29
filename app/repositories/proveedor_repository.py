from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.rut import limpiar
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
    def listar_todos(db: Session) -> list[Proveedor]:
        """También los desactivados: sus facturas siguen contando."""
        sentencia = select(Proveedor).order_by(Proveedor.nombre, Proveedor.id)
        return list(db.scalars(sentencia).all())

    @staticmethod
    def obtener_por_id(db: Session, proveedor_id: int) -> Proveedor | None:
        return db.get(Proveedor, proveedor_id)

    @staticmethod
    def buscar_por_rut(db: Session, rut: str) -> Proveedor | None:
        """
        Compara sin puntos, guion ni mayúsculas (misma expresión que el
        índice único). Si hay uno activo, lo prefiere.
        """
        limpio = func.ltrim(
            func.translate(func.upper(Proveedor.rut), ".- ", ""), "0"
        )
        sentencia = (
            select(Proveedor)
            .where(limpio == limpiar(rut))
            .order_by(Proveedor.estado, Proveedor.id)
            .limit(1)
        )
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
        return ProveedorRepository.actualizar(db, proveedor)
