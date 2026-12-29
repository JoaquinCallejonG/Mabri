from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, Index, Integer, Numeric, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class Producto(Base):
    __tablename__ = "productos"

    # Un código no se repite entre productos activos. Al desactivar uno, su
    # código queda libre; y puede haber varios productos sin código.
    __table_args__ = (
        Index(
            "uq_productos_codigo_activo",
            "codigo_barras",
            unique=True,
            postgresql_where=text("activo"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    codigo_barras: Mapped[str | None] = mapped_column(String(50), nullable=True)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False)
    costo_unitario: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    porcentaje_ganancia: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    precio: Mapped[int] = mapped_column(Integer, nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stock_minimo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    imagen_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())