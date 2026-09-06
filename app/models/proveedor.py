from datetime import datetime

from sqlalchemy import String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Proveedor(Base):
    """
    Proveedor de mercadería. Columnas alineadas 1:1 con la tabla
    `proveedores` que ya existe físicamente en la base real (creada
    fuera de Alembic — ver alembic/versions/xxxx_crear_tabla_factura_detalles.py
    y el README de instalación para cómo reconciliarla).
    """

    __tablename__ = "proveedores"

    id: Mapped[int] = mapped_column(primary_key=True)

    codigo_interno: Mapped[str | None] = mapped_column(String(10), nullable=True)
    rut: Mapped[str] = mapped_column(String(20), nullable=False)
    # Nota: no se declara unique=True aquí porque la tabla real (creada
    # fuera de Alembic) no tiene ese constraint hoy. Si quieres exigir
    # RUT único, hazlo con una migración explícita, no cambiando solo
    # el modelo (Alembic autogenerate lo detectaría como un diff nuevo).
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    direccion: Mapped[str | None] = mapped_column(String(250), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(50), nullable=True)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)

    estado: Mapped[str] = mapped_column(String(30), nullable=False, default="activo")
    # activo | inactivo — mismo criterio de "nunca borrar físico" que Producto

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"Proveedor(id={self.id!r}, nombre={self.nombre!r})"
