from datetime import date, datetime

from sqlalchemy import ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class FacturaCompra(Base):
    """
    Cabecera de una factura de compra a proveedor. El detalle
    producto por producto vive en FacturaDetalle, y cada línea de
    detalle actúa además como "lote FIFO": cuando se registra la
    factura, se generan movimientos de inventario tipo "entrada"
    (uno por línea) vía InventarioService._aplicar_movimiento, y la
    cantidad de cada línea queda disponible para ser consumida en
    orden de entrada por quien implemente el costeo de salidas
    (Ventas, mermas, etc. — no incluido en esta entrega, ver
    factura_service.py).
    """

    __tablename__ = "facturas_compra"

    # La "llave" de una factura: proveedor + número, sin puntos,
    # espacios ni ceros a la izquierda. Las anuladas no cuentan, así se puede volver a ingresar
    # una factura que se anuló por error.
    __table_args__ = (
        Index(
            "uq_facturas_compra_proveedor_numero_vigente",
            "proveedor_id",
            text("ltrim(translate(numero_factura, '. ', ''), '0')"),
            unique=True,
            postgresql_where=text("estado <> 'anulada'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    proveedor_id: Mapped[int] = mapped_column(
        ForeignKey("proveedores.id"), nullable=False, index=True
    )

    numero_factura: Mapped[str] = mapped_column(String(50), nullable=False)
    rut_empresa: Mapped[str] = mapped_column(String(20), nullable=False)

    fecha_emision: Mapped[date] = mapped_column(nullable=False)
    fecha_vencimiento: Mapped[date | None] = mapped_column(nullable=True)

    monto_neto: Mapped[int] = mapped_column(Integer, nullable=False)
    iva: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Lo que la factura cobra además de neto e IVA (flete, otros impuestos,
    # redondeo) o descuenta, si es negativo. monto_total = neto + iva + ajuste.
    ajuste: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    monto_total: Mapped[int] = mapped_column(Integer, nullable=False)

    # Se conserva la columna por compatibilidad con la tabla real, pero
    # deja de usarse como texto libre: el detalle real ahora vive en
    # FacturaDetalle. Queda nullable para no romper filas existentes.
    item_factura: Mapped[str | None] = mapped_column(Text, nullable=True)

    estado: Mapped[str] = mapped_column(String(30), nullable=False, default="pendiente")
    # pendiente | pagada | vencida | anulada

    # PDF guardado, relativo a ARCHIVOS_DIR (ver ArchivoService).
    archivo_path: Mapped[str | None] = mapped_column(String(300), nullable=True)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return (
            f"FacturaCompra(id={self.id!r}, "
            f"numero_factura={self.numero_factura!r}, estado={self.estado!r})"
        )


class FacturaDetalle(Base):
    """
    Línea de una factura de compra: qué producto entró, en qué
    cantidad y a qué costo. Es también el "lote FIFO": al crearse
    queda con cantidad_disponible == cantidad, y cada consumo futuro
    (cuando se implemente el lado de salida, en Ventas u otro módulo)
    debe descontar de acá empezando por la fila con fecha_emision
    (de su factura) más antigua — nunca promediar costos.

    NUEVA TABLA — requiere migración (ver
    alembic/versions/xxxx_crear_tabla_factura_detalles.py). No existe
    hoy ni en `facturas` ni en `facturas_compra`.
    """

    __tablename__ = "factura_detalles"

    id: Mapped[int] = mapped_column(primary_key=True)

    factura_id: Mapped[int] = mapped_column(
        ForeignKey("facturas_compra.id"), nullable=False, index=True
    )
    producto_id: Mapped[int] = mapped_column(
        ForeignKey("productos.id"), nullable=False, index=True
    )

    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    costo_unitario: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)

    # Saldo del lote para costeo FIFO: `cantidad` menos lo que ya salió.
    # Al corregir la factura se mueve junto con `cantidad`; una línea
    # quitada queda en 0 y no se muestra. Al anular, el saldo queda en 0.
    cantidad_disponible: Mapped[int] = mapped_column(Integer, nullable=False)

    def __repr__(self) -> str:
        return (
            f"FacturaDetalle(factura_id={self.factura_id!r}, "
            f"producto_id={self.producto_id!r}, cantidad={self.cantidad!r}, "
            f"cantidad_disponible={self.cantidad_disponible!r})"
        )


class FacturaCambio(Base):
    """Quién hizo qué con una factura. No se edita ni se borra."""

    __tablename__ = "factura_cambios"

    id: Mapped[int] = mapped_column(primary_key=True)
    factura_id: Mapped[int] = mapped_column(
        ForeignKey("facturas_compra.id"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    detalle: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
