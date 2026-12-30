from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Venta(Base):
    """
    Cabecera de una venta. El detalle producto por producto vive en
    VentaDetalle. No se borra ni se edita una venta ya completada: si
    hay que anularla, se usa `VentaService.anular_venta()`, que cambia
    `estado` a "anulada" y revierte inventario/caja — nunca se borra
    la fila (sección 8, punto 10 del Prompt Maestro).
    """

    __tablename__ = "ventas"
    __table_args__ = (
        UniqueConstraint("clave_cobro", name="uq_ventas_clave_cobro"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"),
        nullable=False,
    )

    # Vincula la venta a la sesión de caja en la que se realizó.
    # Decisión confirmada (sección 5.1 de la revisión): se agrega
    # para no depender de una aproximación por fecha.
    caja_sesion_id: Mapped[int | None] = mapped_column(
        ForeignKey("caja_sesiones.id"),
        nullable=True,
        index=True,
    )

    # Opcional: se vende igual sin elegir cliente.
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("clientes.id"),
        nullable=True,
        index=True,
    )

    # Número correlativo de boleta. Usa una secuencia propia
    # (`boleta_numero_seq`), independiente del id interno, para poder
    # reiniciarla o llevarla por separado en el futuro sin tocar la
    # numeración de filas. Se asigna automáticamente por PostgreSQL:
    # no se setea a mano en el código (ver VentaService.crear_venta).
    numero_boleta: Mapped[int] = mapped_column(
        Integer,
        server_default=text("nextval('boleta_numero_seq')"),
        nullable=False,
        unique=True,
    )

    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    descuento: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Pesos que se quitaron (negativo) o agregaron al pagar en efectivo, porque
    # no hay monedas de $1 ni de $5. Con otro medio de pago es 0.
    redondeo: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Lo que se cobró: subtotal - descuento + redondeo.
    total: Mapped[int] = mapped_column(Integer, nullable=False)

    metodo_pago: Mapped[str] = mapped_column(String(30), nullable=False)
    # efectivo | debito | credito | transferencia

    monto_recibido: Mapped[int | None] = mapped_column(Integer, nullable=True)

    estado: Mapped[str] = mapped_column(
        String(20), nullable=False, default="completada"
    )
    # completada | anulada

    # Vacío en las anuladas antes de que fuera obligatorio.
    motivo_anulacion: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # La genera la pantalla en cada cobro. Si un cobro llega dos veces, por un
    # corte de internet, la base no lo guarda de nuevo.
    clave_cobro: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )

    fecha_venta: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return (
            f"Venta(id={self.id!r}, numero_boleta={self.numero_boleta!r}, "
            f"total={self.total!r}, estado={self.estado!r})"
        )


class VentaDetalle(Base):
    """
    Línea de una venta. `precio_unitario` queda congelado al momento
    de la venta (no se recalcula si el producto cambia de precio
    después). `costo_total` también: es lo que costó la mercadería de
    esta línea según los lotes de los que salió (ver VentaConsumo).
    """

    __tablename__ = "venta_detalles"

    id: Mapped[int] = mapped_column(primary_key=True)

    venta_id: Mapped[int] = mapped_column(
        ForeignKey("ventas.id"), nullable=False, index=True
    )
    producto_id: Mapped[int] = mapped_column(
        ForeignKey("productos.id"), nullable=False, index=True
    )

    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_unitario: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)

    # Vacío en las ventas anteriores a este dato: no se inventa.
    costo_total: Mapped[int | None] = mapped_column(Integer, nullable=True)

    def __repr__(self) -> str:
        return (
            f"VentaDetalle(venta_id={self.venta_id!r}, "
            f"producto_id={self.producto_id!r}, cantidad={self.cantidad!r})"
        )


class VentaConsumo(Base):
    """
    De qué lote salió cada parte de una línea de venta, y a qué costo.
    Permite devolver la mercadería al mismo lote si la venta se anula.
    """

    __tablename__ = "venta_consumos"

    id: Mapped[int] = mapped_column(primary_key=True)

    venta_detalle_id: Mapped[int] = mapped_column(
        ForeignKey("venta_detalles.id"), nullable=False, index=True
    )
    # Vacío si el stock no venía de una factura.
    factura_detalle_id: Mapped[int | None] = mapped_column(
        ForeignKey("factura_detalles.id"), nullable=True, index=True
    )

    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    costo_unitario: Mapped[int] = mapped_column(Integer, nullable=False)
