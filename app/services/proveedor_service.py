from sqlalchemy.orm import Session

from app.models.proveedor import Proveedor
from app.repositories.proveedor_repository import ProveedorRepository


class ProveedorService:
    """
    Reglas de negocio de proveedores. Deliberadamente simple: es un
    catálogo de apoyo para Facturas, no un módulo con flujos propios.
    """

    @staticmethod
    def listar_activos(db: Session) -> list[Proveedor]:
        return ProveedorRepository.listar_activos(db)

    @staticmethod
    def obtener_por_id(db: Session, proveedor_id: int) -> Proveedor | None:
        return ProveedorRepository.obtener_por_id(db, proveedor_id)

    @staticmethod
    def crear_proveedor(
        db: Session,
        rut: str,
        nombre: str,
        codigo_interno: str | None = None,
        direccion: str | None = None,
        email: str | None = None,
        telefono: str | None = None,
        descripcion: str | None = None,
    ) -> Proveedor:
        existente = ProveedorRepository.buscar_por_rut(db, rut)
        if existente is not None:
            raise ValueError(f"Ya existe un proveedor con RUT {rut}.")

        proveedor = Proveedor(
            rut=rut,
            nombre=nombre,
            codigo_interno=codigo_interno,
            direccion=direccion,
            email=email,
            telefono=telefono,
            descripcion=descripcion,
        )
        return ProveedorRepository.crear(db, proveedor)

    @staticmethod
    def modificar_proveedor(db: Session, proveedor_id: int, **cambios) -> Proveedor:
        proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
        if proveedor is None:
            raise ValueError("Proveedor no encontrado.")

        for campo, valor in cambios.items():
            setattr(proveedor, campo, valor)

        return ProveedorRepository.actualizar(db, proveedor)

    @staticmethod
    def desactivar_proveedor(db: Session, proveedor_id: int) -> Proveedor:
        proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
        if proveedor is None:
            raise ValueError("Proveedor no encontrado.")
        return ProveedorRepository.desactivar(db, proveedor)
