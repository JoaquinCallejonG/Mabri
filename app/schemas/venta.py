from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


MetodoPago = Literal["efectivo", "debito", "credito", "transferencia"]
EstadoVenta = Literal["completada", "anulada"]


class ItemCarrito(BaseModel):
    producto_id: int
    cantidad: int = Field(gt=0)


class VentaCrear(BaseModel):
    items: list[ItemCarrito]
    metodo_pago: MetodoPago
    descuento: int = Field(default=0, ge=0)
    monto_recibido: int | None = None


class VentaAnular(BaseModel):
    motivo: str | None = Field(default=None, max_length=255)


class VentaLectura(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero_boleta: int
    usuario_id: int
    caja_sesion_id: int | None
    subtotal: int
    descuento: int
    total: int
    metodo_pago: MetodoPago
    monto_recibido: int | None
    estado: EstadoVenta
    fecha_venta: datetime
