from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MovimientoInventario(Base):
    """
    Registro inmutable de cada cambio de stock de un producto.

    Nunca se edita ni se borra un movimiento ya creado: si hay que
    corregir un error, se registra un nuevo movimiento de ajuste.
    El stock vigente (`productos.stock`) es una foto rápida; este
    historial es la fuente de verdad de "por qué cambió el stock".
    """

    __tablename__ = "movimientos_inventario"

    id: Mapped[int] = mapped_column(primary_key=True)

    producto_id: Mapped[int] = mapped_column(
        ForeignKey("productos.id"),
        nullable=False,
        index=True,
    )

    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    # valores usados hoy por la vista: "entrada" | "salida" | "ajuste"

    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_anterior: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_nuevo: Mapped[int] = mapped_column(Integer, nullable=False)

    motivo: Mapped[str | None] = mapped_column(String(150), nullable=True)

    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"),
        nullable=False,
    )

    fecha_movimiento: Mapped[datetime] = mapped_column(
        server_default=func.now(),
    )

    def __repr__(self) -> str:
        return (
            f"MovimientoInventario(id={self.id!r}, "
            f"producto_id={self.producto_id!r}, "
            f"tipo={self.tipo!r}, cantidad={self.cantidad!r})"
        )
