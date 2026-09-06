from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


EstadoFactura = Literal["pendiente", "pagada", "vencida", "anulada"]


class FacturaDetalleCrear(BaseModel):
    producto_id: int
    cantidad: int = Field(gt=0)
    costo_unitario: int = Field(ge=0)


class FacturaCrear(BaseModel):
    proveedor_id: int
    numero_factura: str = Field(min_length=1, max_length=50)
    rut_empresa: str = Field(min_length=1, max_length=20)
    fecha_emision: date
    fecha_vencimiento: date | None = None
    porcentaje_iva: float = Field(default=19.0, ge=0)
    detalles: list[FacturaDetalleCrear] = Field(min_length=1)


class FacturaDetalleLectura(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    producto_id: int
    cantidad: int
    costo_unitario: int
    subtotal: int
    cantidad_disponible: int


class FacturaLectura(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proveedor_id: int
    numero_factura: str
    rut_empresa: str
    fecha_emision: date
    fecha_vencimiento: date | None
    monto_neto: int
    iva: int
    monto_total: int
    estado: EstadoFactura
    created_at: datetime
