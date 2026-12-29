from datetime import datetime

from sqlalchemy import Boolean, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Cliente(Base):
    """
    Cliente del almacén. Es opcional en una venta y no lleva deuda: en
    Mabri no hay fiado. No se borra, se desactiva, para no perder sus compras.
    """

    __tablename__ = "clientes"

    __table_args__ = (
        Index(
            "uq_clientes_rut_activo",
            "rut",
            unique=True,
            postgresql_where=text("activo"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    rut: Mapped[str | None] = mapped_column(String(20), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)
    activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"Cliente(id={self.id!r}, nombre={self.nombre!r})"
