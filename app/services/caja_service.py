from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.fechas import ahora, hoy
from app.models.caja import CajaMovimiento, CajaSesion
from app.repositories.caja_repository import (
    CajaMovimientoRepository,
    CajaSesionRepository,
)
from app.repositories.usuario_repository import UsuarioRepository
from app.repositories.venta_repository import VentaRepository

# Tope contra errores de tecleo o el lector escribiendo en un campo de dinero.
MAX_MONTO = 100_000_000

# Por qué entra o sale efectivo sin ser una venta. La pantalla las lee desde aquí.
CATEGORIAS = {
    "RETIRO": {
        "proveedor": "Pago a proveedor",
        "gasto": "Gasto del local",
        "retiro_dueno": "Retiro del dueño",
        "otro": "Otro",
    },
    "INGRESO": {
        "sencillo": "Sencillo para vuelto",
        "aporte": "Aporte del dueño",
        "otro": "Otro",
    },
}

CIERRES_POR_PAGINA = 30

INDICE_UNA_CAJA = "uq_caja_sesiones_una_abierta"


def pesos(monto: int) -> str:
    return f"${monto:,}".replace(",", ".")


def validar_tope(monto: int) -> None:
    if monto > MAX_MONTO:
        raise ValueError(f"El monto supera {pesos(MAX_MONTO)}. Revísalo.")


class CajaService:
    @staticmethod
    def obtener_sesion_abierta(db: Session) -> CajaSesion | None:
        return CajaSesionRepository.obtener_abierta(db)

    @staticmethod
    def obtener_ultimo_cierre(db: Session) -> CajaSesion | None:
        cierres = CajaSesionRepository.listar_cerradas(db, limite=1)
        return cierres[0] if cierres else None

    @staticmethod
    def abrir_caja(
        db: Session,
        turno: str,
        monto_inicial: int,
        usuario_id: int,
    ) -> CajaSesion:
        if CajaSesionRepository.obtener_abierta(db) is not None:
            raise ValueError("Ya existe una caja abierta.")

        if not turno.strip():
            raise ValueError("Debes indicar el turno.")
        if len(turno.strip()) > 30:
            raise ValueError("El nombre del turno admite hasta 30 letras.")

        if monto_inicial < 0:
            raise ValueError("El monto inicial no puede ser negativo.")
        validar_tope(monto_inicial)

        sesion = CajaSesion(
            usuario_apertura_id=usuario_id,
            turno=turno.strip(),
            monto_inicial=monto_inicial,
            estado="abierta",
        )

        # Si dos personas abren a la vez, ambas pasan la consulta de arriba:
        # quien decide es el índice único de la base.
        try:
            return CajaSesionRepository.crear(db, sesion)
        except IntegrityError as error:
            db.rollback()
            if INDICE_UNA_CAJA not in str(error.orig):
                raise
            raise ValueError("Ya existe una caja abierta.") from error

    @staticmethod
    def obtener_resumen_turno(db: Session, sesion: CajaSesion) -> dict:
        """
        Ventas por medio de pago y efectivo que debería haber en el cajón:
        inicial + ventas en efectivo + ingresos - retiros - devoluciones.
        """

        ventas = VentaRepository.listar_por_sesion(db, sesion.id)

        resumen = {
            "cantidad_ventas": len(ventas),
            "total_ventas": 0,
            "total_efectivo": 0,
            "total_debito": 0,
            "total_credito": 0,
            "total_transferencia": 0,
            "redondeo": 0,  # ya está dentro de los totales
        }

        for venta in ventas:
            resumen["total_ventas"] += venta.total
            resumen["redondeo"] += venta.redondeo
            clave = f"total_{venta.metodo_pago}"

            if clave in resumen:
                resumen[clave] += venta.total

        manuales = CajaMovimientoRepository.sumar_manuales(db, sesion.id)
        devoluciones = CajaMovimientoRepository.sumar_devoluciones_de_otros_turnos(
            db, sesion.id
        )

        resumen["ingresos"] = manuales.get("INGRESO", 0)
        resumen["retiros"] = -manuales.get("RETIRO", 0)
        resumen["devoluciones"] = -devoluciones
        resumen["efectivo_esperado"] = (
            sesion.monto_inicial
            + resumen["total_efectivo"]
            + resumen["ingresos"]
            - resumen["retiros"]
            - resumen["devoluciones"]
        )

        return resumen

    @staticmethod
    def exigir_efectivo(db: Session, sesion: CajaSesion, monto: int) -> None:
        """No puede salir de la caja más efectivo del que hay."""
        disponible = CajaService.obtener_resumen_turno(db, sesion)["efectivo_esperado"]

        if monto > disponible:
            raise ValueError(
                f"Solo hay {pesos(disponible)} en efectivo en la caja y se "
                f"intentan sacar {pesos(monto)}."
            )

    @staticmethod
    def registrar_movimiento(
        db: Session,
        tipo: str,
        monto: int,
        categoria: str,
        descripcion: str,
        usuario_id: int,
        repetir: bool = False,
    ) -> CajaMovimiento:
        """
        Efectivo que entra o sale sin ser venta, como pagar al panadero. Uno
        igual a otro del turno se rechaza, salvo que confirmen con `repetir`.
        """

        if tipo not in CATEGORIAS:
            raise ValueError("Indica si es un ingreso o retiro.")
        if categoria not in CATEGORIAS[tipo]:
            raise ValueError("Elige el motivo del movimiento.")
        if monto <= 0:
            raise ValueError("El monto debe ser mayor a cero.")
        validar_tope(monto)

        descripcion = (descripcion or "").strip()
        if not descripcion:
            raise ValueError("Escribe a quién o para qué es el dinero.")

        sesion = CajaSesionRepository.obtener_abierta(db, bloquear=True)
        if sesion is None:
            raise ValueError("No hay una caja abierta.")

        monto_firmado = -monto if tipo == "RETIRO" else monto
        if not repetir:
            CajaService._rechazar_repetido(db, sesion, tipo, monto_firmado, descripcion)

        if tipo == "RETIRO":
            CajaService.exigir_efectivo(db, sesion, monto)

        movimiento = CajaMovimiento(
            caja_sesion_id=sesion.id,
            tipo_movimiento=tipo,
            origen=categoria,
            monto=monto_firmado,
            fecha=hoy(),
            descripcion=descripcion[:255],
            usuario_id=usuario_id,
        )
        CajaMovimientoRepository.crear(db, movimiento)
        db.commit()

        return movimiento

    @staticmethod
    def _rechazar_repetido(
        db: Session, sesion: CajaSesion, tipo: str, monto: int, descripcion: str
    ) -> None:
        def igualar(texto: str | None) -> str:
            return " ".join((texto or "").split()).casefold()

        for otro in CajaMovimientoRepository.listar_manuales(db, sesion.id):
            if (otro.tipo_movimiento, otro.monto) == (tipo, monto) and igualar(
                otro.descripcion
            ) == igualar(descripcion):
                raise ValueError(
                    f"Ya hay un {tipo.lower()} igual en este turno: {pesos(abs(monto))}, "
                    f"{otro.descripcion}, a las {otro.created_at:%H:%M}. Si es "
                    "otro, regístralo de nuevo y confírmalo."
                )

    @staticmethod
    def listar_cierres(db: Session, antes_de: int | None = None) -> dict:
        """Una página de turnos cerrados y el id para pedir la siguiente."""
        sesiones = CajaSesionRepository.listar_cerradas(
            db, CIERRES_POR_PAGINA + 1, antes_de
        )
        hay_mas = len(sesiones) > CIERRES_POR_PAGINA
        sesiones = sesiones[:CIERRES_POR_PAGINA]
        movimientos = CajaMovimientoRepository.resumir_turnos(
            db, [sesion.id for sesion in sesiones]
        )
        nombres = CajaService._nombres(db, sesiones)

        return {
            "cierres": [
                {
                    "sesion": sesion,
                    "cerro": nombres.get(sesion.usuario_cierre_id, "Sin dato"),
                    "retiros": -movimientos.get((sesion.id, "RETIRO"), (0, 0))[1],
                    "anulaciones": movimientos.get(
                        (sesion.id, "ANULACION_VENTA"), (0, 0)
                    )[0],
                }
                for sesion in sesiones
            ],
            "siguiente": sesiones[-1].id if hay_mas else None,
        }

    @staticmethod
    def obtener_cierre(db: Session, sesion_id: int) -> dict:
        """
        Todo lo de un turno cerrado. Lo contado, lo esperado y la diferencia son
        los que se guardaron al cerrar: no se vuelven a calcular.
        """
        sesion = CajaSesionRepository.obtener_por_id(db, sesion_id)
        if sesion is None or sesion.estado != "cerrada":
            raise ValueError("Ese cierre de caja no existe.")
        nombres = CajaService._nombres(db, [sesion])

        return {
            "sesion": sesion,
            "abrio": nombres.get(sesion.usuario_apertura_id, "Sin dato"),
            "cerro": nombres.get(sesion.usuario_cierre_id, "Sin dato"),
            "resumen": CajaService.obtener_resumen_turno(db, sesion),
            "anulado_despues": CajaMovimientoRepository.sumar_anuladas_despues(
                db, sesion.id
            ),
            "movimientos": CajaService.listar_movimientos(db, sesion),
            "anulaciones": [
                {
                    "hora": movimiento.created_at.strftime("%H:%M"),
                    "numero_boleta": venta.numero_boleta,
                    "metodo_pago": venta.metodo_pago,
                    "total": venta.total,
                    "motivo": venta.motivo_anulacion,
                    "usuario": nombre or "Sin dato",
                    "de_otro_turno": venta.caja_sesion_id != sesion.id,
                }
                for movimiento, venta, nombre in (
                    CajaMovimientoRepository.listar_anulaciones(db, sesion.id)
                )
            ],
        }

    @staticmethod
    def _nombres(db: Session, sesiones: list[CajaSesion]) -> dict[int, str]:
        ids = {s.usuario_apertura_id for s in sesiones} | {
            s.usuario_cierre_id for s in sesiones if s.usuario_cierre_id
        }
        return UsuarioRepository.nombres_por_id(db, ids)

    @staticmethod
    def listar_movimientos(db: Session, sesion: CajaSesion) -> list[dict]:
        return [
            {
                "hora": movimiento.created_at.strftime("%H:%M"),
                "tipo": movimiento.tipo_movimiento,
                "categoria": CATEGORIAS[movimiento.tipo_movimiento].get(
                    movimiento.origen, "Otro"
                ),
                "descripcion": movimiento.descripcion,
                "monto": movimiento.monto,
            }
            for movimiento in CajaMovimientoRepository.listar_manuales(db, sesion.id)
        ]

    @staticmethod
    def cerrar_caja(
        db: Session,
        efectivo_contado: int,
        usuario_id: int,
        observacion: str | None = None,
    ) -> tuple[CajaSesion, int]:
        sesion = CajaSesionRepository.obtener_abierta(db, bloquear=True)

        if sesion is None:
            raise ValueError("No hay una caja abierta para cerrar.")

        if efectivo_contado < 0:
            raise ValueError("El efectivo contado no puede ser negativo.")
        validar_tope(efectivo_contado)

        monto_esperado = CajaService.obtener_resumen_turno(db, sesion)[
            "efectivo_esperado"
        ]
        diferencia = efectivo_contado - monto_esperado
        observacion = (observacion or "").strip()[:255] or None

        if diferencia != 0 and observacion is None:
            falta_o_sobra = "Faltan" if diferencia < 0 else "Sobran"
            raise ValueError(
                f"{falta_o_sobra} {pesos(abs(diferencia))}. "
                "Escribe el motivo de la diferencia para cerrar."
            )

        sesion.efectivo_contado = efectivo_contado
        sesion.monto_esperado = monto_esperado
        sesion.diferencia = diferencia
        sesion.observacion = observacion
        sesion.estado = "cerrada"
        sesion.usuario_cierre_id = usuario_id
        sesion.fecha_cierre = ahora()

        CajaSesionRepository.guardar(db, sesion)

        return sesion, diferencia
