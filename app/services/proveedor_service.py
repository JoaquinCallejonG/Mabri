import re
import unicodedata

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import rut as ruts
from app.models.proveedor import Proveedor
from app.repositories.proveedor_repository import ProveedorRepository

MAXIMOS = {
    "nombre": 150,
    "codigo_interno": 10,
    "direccion": 250,
    "email": 150,
    "telefono": 50,
    "descripcion": 1000,
}


def _comparable(nombre: str) -> str:
    """'  Distribuidora Ñuñoa S.A. ' -> 'distribuidora nunoa sa'."""
    sin_tildes = unicodedata.normalize("NFD", nombre.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", "", sin_tildes).split())


class ProveedorService:
    """
    Alta, edición y revisión de proveedores.

    Un *error* impide guardar (RUT inválido o repetido). Una *advertencia*
    deja guardar, pero el proveedor queda "por revisar".
    """

    @staticmethod
    def listar_activos(db: Session) -> list[Proveedor]:
        return ProveedorRepository.listar_activos(db)

    @staticmethod
    def obtener_por_id(db: Session, proveedor_id: int) -> Proveedor | None:
        return ProveedorRepository.obtener_por_id(db, proveedor_id)

    # ---------------------------------------------------------------- revisión

    @staticmethod
    def por_revisar(proveedor: Proveedor) -> list[str]:
        """Qué le falta a un proveedor ya guardado para estar completo."""
        faltas = []
        if not ruts.es_valido(proveedor.rut):
            faltas.append("RUT no válido")
        if not (proveedor.telefono or proveedor.email):
            faltas.append("Sin teléfono ni correo")
        if not proveedor.direccion:
            faltas.append("Sin dirección")
        return faltas

    @staticmethod
    def revisar_datos(
        db: Session, datos: dict, proveedor: Proveedor | None = None
    ) -> dict:
        """
        Revisa un formulario sin guardar nada. `proveedor` es el que se está
        editando. Devuelve los datos limpios, errores y advertencias.
        """
        limpios = {campo: (valor or "").strip() or None for campo, valor in datos.items()}
        errores, advertencias = [], []

        for campo, maximo in MAXIMOS.items():
            if len(limpios.get(campo) or "") > maximo:
                errores.append(f"El dato {campo} admite hasta {maximo} letras.")

        if not limpios.get("nombre"):
            errores.append("Escribe el nombre del proveedor.")

        rut = limpios.get("rut") or ""
        try:
            limpios["rut"] = ruts.formatear(rut)
        except ValueError as error:
            # Un RUT antiguo mal escrito no impide corregir el resto.
            if proveedor is not None and ruts.limpiar(rut) == ruts.limpiar(proveedor.rut):
                limpios["rut"] = proveedor.rut
                advertencias.append(str(error))
            else:
                errores.append(str(error))
        else:
            otro = ProveedorRepository.buscar_por_rut(db, rut)
            if otro is not None and otro is not proveedor:
                errores.append(ProveedorService._mensaje_repetido(otro))

        if limpios.get("nombre"):
            for otro in ProveedorRepository.listar_activos(db):
                if otro is not proveedor and _comparable(otro.nombre) == _comparable(
                    limpios["nombre"]
                ):
                    advertencias.append(
                        f"Ya hay un proveedor llamado {otro.nombre}, con RUT {otro.rut}."
                    )

        if not (limpios.get("telefono") or limpios.get("email")):
            advertencias.append("Falta un teléfono o correo para contactarlo.")
        if not limpios.get("direccion"):
            advertencias.append("Falta la dirección.")

        return {"datos": limpios, "errores": errores, "advertencias": advertencias}

    @staticmethod
    def _mensaje_repetido(otro: Proveedor) -> str:
        if otro.estado == "activo":
            return f"El RUT {otro.rut} ya está registrado: es {otro.nombre}."
        return (
            f"El RUT {otro.rut} es de {otro.nombre}, que está desactivado. "
            "Reactívalo en Proveedores en vez de crearlo de nuevo."
        )

    # ---------------------------------------------------------------- cambios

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
        proveedor = Proveedor(estado="activo")
        datos = ProveedorService._exigir_correcto(
            db,
            {
                "rut": rut,
                "nombre": nombre,
                "codigo_interno": codigo_interno,
                "direccion": direccion,
                "email": email,
                "telefono": telefono,
                "descripcion": descripcion,
            },
        )
        for campo, valor in datos.items():
            setattr(proveedor, campo, valor)
        db.add(proveedor)
        return ProveedorService._confirmar(db, proveedor)

    @staticmethod
    def modificar_proveedor(db: Session, proveedor_id: int, **cambios) -> Proveedor:
        proveedor = ProveedorService._exigir(db, proveedor_id)
        actuales = {campo: getattr(proveedor, campo) for campo in ("rut", *MAXIMOS)}
        datos = ProveedorService._exigir_correcto(db, {**actuales, **cambios}, proveedor)

        for campo, valor in datos.items():
            setattr(proveedor, campo, valor)
        return ProveedorService._confirmar(db, proveedor)

    @staticmethod
    def desactivar_proveedor(db: Session, proveedor_id: int) -> Proveedor:
        return ProveedorRepository.desactivar(
            db, ProveedorService._exigir(db, proveedor_id)
        )

    @staticmethod
    def reactivar_proveedor(db: Session, proveedor_id: int) -> Proveedor:
        proveedor = ProveedorService._exigir(db, proveedor_id)
        otro = ProveedorRepository.buscar_por_rut(db, proveedor.rut)
        if otro is not None and otro is not proveedor and otro.estado == "activo":
            raise ValueError(ProveedorService._mensaje_repetido(otro))
        proveedor.estado = "activo"
        return ProveedorService._confirmar(db, proveedor)

    @staticmethod
    def _exigir(db: Session, proveedor_id: int) -> Proveedor:
        proveedor = ProveedorRepository.obtener_por_id(db, proveedor_id)
        if proveedor is None:
            raise ValueError("Proveedor no encontrado.")
        return proveedor

    @staticmethod
    def _exigir_correcto(
        db: Session, datos: dict, proveedor: Proveedor | None = None
    ) -> dict:
        revision = ProveedorService.revisar_datos(db, datos, proveedor)
        if revision["errores"]:
            raise ValueError(" ".join(revision["errores"]))
        return revision["datos"]

    @staticmethod
    def _confirmar(db: Session, proveedor: Proveedor) -> Proveedor:
        # Dos altas a la vez con el mismo RUT: decide el índice de la base.
        try:
            return ProveedorRepository.actualizar(db, proveedor)
        except IntegrityError as error:
            db.rollback()
            if "uq_proveedores_rut_activo" not in str(error.orig):
                raise
            raise ValueError("Ya existe un proveedor con ese RUT.") from error
