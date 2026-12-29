from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import rut as ruts
from app.models.cliente import Cliente
from app.repositories.cliente_repository import ClienteRepository
from app.repositories.venta_repository import VentaRepository
from app.services.venta_service import VentaService

SIN_COMPRAS = {"compras": 0, "total": 0, "ultima": None}


def _texto(valor: str | None, maximo: int) -> str | None:
    valor = (valor or "").strip()
    if len(valor) > maximo:
        raise ValueError(f"Hay un dato demasiado largo: admite hasta {maximo} letras.")
    return valor or None


class ClienteService:
    @staticmethod
    def listar_activos(db: Session) -> list[Cliente]:
        return ClienteRepository.listar(db, solo_activos=True)

    @staticmethod
    def listar_con_compras(db: Session) -> list[dict]:
        """Todos los clientes, también desactivados, con lo que han comprado."""
        resumen = VentaRepository.resumir_por_cliente(db)
        return [
            {"cliente": cliente, **resumen.get(cliente.id, SIN_COMPRAS)}
            for cliente in ClienteRepository.listar(db)
        ]

    @staticmethod
    def obtener_ficha(db: Session, cliente_id: int) -> dict:
        cliente = ClienteService._exigir(db, cliente_id)
        ventas = VentaService.listar_de_cliente(db, cliente_id)
        vigentes = [venta for venta in ventas if venta["estado"] == "completada"]
        total = sum(venta["total"] for venta in vigentes)
        return {
            "cliente": cliente,
            "ventas": ventas,
            "compras": len(vigentes),
            "anuladas": len(ventas) - len(vigentes),
            "total": total,
            "promedio": round(total / len(vigentes)) if vigentes else 0,
        }

    @staticmethod
    def guardar(
        db: Session,
        nombre: str,
        rut: str | None = None,
        telefono: str | None = None,
        email: str | None = None,
        notas: str | None = None,
        cliente_id: int | None = None,
    ) -> Cliente:
        """Crea, o edita si viene `cliente_id`. Solo el nombre es obligatorio."""
        cliente = (
            Cliente(activo=True)
            if cliente_id is None
            else ClienteService._exigir(db, cliente_id)
        )
        datos = {
            "nombre": _texto(nombre, 120),
            "rut": ruts.formatear(rut) if (rut or "").strip() else None,
            "telefono": _texto(telefono, 50),
            "email": _texto(email, 150),
            "notas": _texto(notas, 500),
        }
        if datos["nombre"] is None:
            raise ValueError("Escribe el nombre del cliente.")
        if cliente.activo:
            ClienteService._exigir_rut_libre(db, datos["rut"], cliente_id)

        for campo, valor in datos.items():
            setattr(cliente, campo, valor)
        return ClienteService._confirmar(db, cliente)

    @staticmethod
    def cambiar_estado(db: Session, cliente_id: int, activo: bool) -> Cliente:
        cliente = ClienteService._exigir(db, cliente_id)
        if activo:
            ClienteService._exigir_rut_libre(db, cliente.rut, cliente_id)
        cliente.activo = activo
        return ClienteService._confirmar(db, cliente)

    @staticmethod
    def _exigir(db: Session, cliente_id: int) -> Cliente:
        cliente = ClienteRepository.obtener_por_id(db, cliente_id)
        if cliente is None:
            raise ValueError("Cliente no encontrado.")
        return cliente

    @staticmethod
    def _exigir_rut_libre(db: Session, rut: str | None, propio: int | None) -> None:
        otro = ClienteRepository.buscar_activo_por_rut(db, rut) if rut else None
        if otro is not None and otro.id != propio:
            raise ValueError(f"El RUT {rut} ya es de {otro.nombre}.")

    @staticmethod
    def _confirmar(db: Session, cliente: Cliente) -> Cliente:
        # Dos altas a la vez con el mismo RUT: decide el índice de la base.
        try:
            return ClienteRepository.guardar(db, cliente)
        except IntegrityError as error:
            db.rollback()
            raise ValueError("Ya existe un cliente con ese RUT.") from error
