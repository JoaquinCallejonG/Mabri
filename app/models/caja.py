from datetime import date, datetime

from sqlalchemy import ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CajaSesion(Base):
    """
    Un turno de caja: desde que se abre hasta que se cierra.

    `monto_esperado` y `diferencia` se agregan ahora como columnas
    persistidas (decisión confirmada, sección 5.3 de la revisión
    original): antes solo se calculaban al cerrar y se mostraban en
    el mensaje, sin guardarse. `efectivo_contado` ya existía en la
    tabla real y cumple el rol de "monto real contado".
    """

    __tablename__ = "caja_sesiones"

    # Una sola caja abierta a la vez, aunque dos personas abran juntas.
    __table_args__ = (
        Index(
            "uq_caja_sesiones_una_abierta",
            "estado",
            unique=True,
            postgresql_where=text("estado = 'abierta'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    usuario_apertura_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    usuario_cierre_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    turno: Mapped[str] = mapped_column(String(30), nullable=False)
    monto_inicial: Mapped[int] = mapped_column(Integer, nullable=False)
    efectivo_contado: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Nuevas columnas (decisión confirmada): permiten reportar
    # diferencias de caja históricas en el dashboard, no solo en el
    # momento del cierre.
    monto_esperado: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diferencia: Mapped[int | None] = mapped_column(Integer, nullable=True)

    observacion: Mapped[str | None] = mapped_column(String(255), nullable=True)

    estado: Mapped[str] = mapped_column(
        String(20), nullable=False, default="abierta"
    )
    # abierta | cerrada

    fecha_apertura: Mapped[datetime] = mapped_column(server_default=func.now())
    fecha_cierre: Mapped[datetime | None] = mapped_column(nullable=True)

    def __repr__(self) -> str:
        return f"CajaSesion(id={self.id!r}, estado={self.estado!r})"


class CajaMovimiento(Base):
    """
    Registro general de movimientos de caja: ventas, anulaciones,
    ingresos y retiros que no son ventas.

    `caja_sesion_id` se agrega ahora (decisión confirmada, sección
    5.1) para vincular cada movimiento a la sesión de caja en la que
    ocurrió, en vez de aproximar por fecha.
    """

    __tablename__ = "caja_movimientos"

    id: Mapped[int] = mapped_column(primary_key=True)

    caja_sesion_id: Mapped[int | None] = mapped_column(
        ForeignKey("caja_sesiones.id"), nullable=True, index=True
    )

    tipo_movimiento: Mapped[str] = mapped_column(String(30), nullable=False)
    # VENTA | ANULACION_VENTA | INGRESO | RETIRO

    origen: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # "venta", o la categoría del ingreso/retiro (ver CATEGORIAS en
    # caja_service.py): para saber qué generó el movimiento

    referencia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # id de la venta cuando origen == "venta" (sin FK dura: origen puede variar)

    monto: Mapped[int] = mapped_column(Integer, nullable=False)
    # Lo que sale de la caja es negativo: RETIRO y ANULACION_VENTA.

    # Quién lo registró. Vacío en los movimientos anteriores a este dato.
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    fecha: Mapped[date] = mapped_column(nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return (
            f"CajaMovimiento(tipo_movimiento={self.tipo_movimiento!r}, "
            f"monto={self.monto!r})"
        )
