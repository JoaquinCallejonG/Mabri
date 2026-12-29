from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Bodega(Base):
    """Lugar donde se guarda mercadería fuera de la sala de ventas."""

    __tablename__ = "bodegas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    ubicacion: Mapped[str | None] = mapped_column(String(250), nullable=True)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[str] = mapped_column(
        String(30), nullable=False, default="activo", server_default="activo"
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MovimientoBodega(Base):
    """
    Mercadería que entra o sale de una bodega. No cambia `productos.stock`,
    que es el total del almacén: solo dice dónde está. Lo que hay en una bodega
    es la suma de sus movimientos; el resto del stock está en la sala de ventas.
    """

    __tablename__ = "movimientos_bodega"

    id: Mapped[int] = mapped_column(primary_key=True)
    producto_id: Mapped[int] = mapped_column(
        ForeignKey("productos.id"), nullable=False, index=True
    )
    bodega_id: Mapped[int] = mapped_column(
        ForeignKey("bodegas.id"), nullable=False, index=True
    )
    tipo_movimiento: Mapped[str] = mapped_column(String(30), nullable=False)
    # entrada | salida
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    origen: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # manual | traslado | factura | ajuste_stock
    referencia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # factura: id de la factura. traslado: id del movimiento de salida.
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
