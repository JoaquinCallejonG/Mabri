from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cliente import Cliente


class ClienteRepository:
    @staticmethod
    def listar(db: Session, solo_activos: bool = False) -> list[Cliente]:
        sentencia = select(Cliente).order_by(Cliente.nombre, Cliente.id)
        if solo_activos:
            sentencia = sentencia.where(Cliente.activo)
        return list(db.scalars(sentencia).all())

    @staticmethod
    def obtener_por_id(db: Session, cliente_id: int) -> Cliente | None:
        return db.get(Cliente, cliente_id)

    @staticmethod
    def por_ids(db: Session, cliente_ids) -> dict[int, Cliente]:
        if not cliente_ids:
            return {}
        sentencia = select(Cliente).where(Cliente.id.in_(cliente_ids))
        return {cliente.id: cliente for cliente in db.scalars(sentencia)}

    @staticmethod
    def buscar_activo_por_rut(db: Session, rut: str) -> Cliente | None:
        """`rut` ya formateado: así se guardan todos."""
        return db.scalar(select(Cliente).where(Cliente.rut == rut, Cliente.activo))

    @staticmethod
    def guardar(db: Session, cliente: Cliente) -> Cliente:
        db.add(cliente)
        db.commit()
        db.refresh(cliente)
        return cliente
