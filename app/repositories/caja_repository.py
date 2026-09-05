from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.caja import CajaMovimiento, CajaSesion


class CajaSesionRepository:
    @staticmethod
    def obtener_abierta(db: Session) -> CajaSesion | None:
        sentencia = select(CajaSesion).where(CajaSesion.estado == "abierta")

        return db.scalar(sentencia)

    @staticmethod
    def obtener_por_id(db: Session, sesion_id: int) -> CajaSesion | None:
        return db.get(CajaSesion, sesion_id)

    @staticmethod
    def crear(db: Session, sesion: CajaSesion) -> CajaSesion:
        db.add(sesion)
        db.commit()
        db.refresh(sesion)

        return sesion

    @staticmethod
    def guardar(db: Session, sesion: CajaSesion) -> CajaSesion:
        db.commit()
        db.refresh(sesion)

        return sesion


class CajaMovimientoRepository:
    @staticmethod
    def crear(db: Session, movimiento: CajaMovimiento) -> CajaMovimiento:
        db.add(movimiento)
        db.flush()

        return movimiento

    @staticmethod
    def listar_ultimos(db: Session, limite: int = 20) -> list[CajaMovimiento]:
        sentencia = (
            select(CajaMovimiento)
            .order_by(CajaMovimiento.created_at.desc())
            .limit(limite)
        )

        return list(db.scalars(sentencia).all())

    @staticmethod
    def listar_por_sesion(
        db: Session, caja_sesion_id: int
    ) -> list[CajaMovimiento]:
        sentencia = (
            select(CajaMovimiento)
            .where(CajaMovimiento.caja_sesion_id == caja_sesion_id)
            .order_by(CajaMovimiento.created_at.asc())
        )

        return list(db.scalars(sentencia).all())
