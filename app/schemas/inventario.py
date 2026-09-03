from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TipoMovimiento = Literal["entrada", "salida", "ajuste"]


class MovimientoInventarioCrear(BaseModel):
    """
    Validación de entrada para registrar un movimiento.

    Hoy `routes/inventario.py` recibe el formulario con `Form(...)`
    directamente (mismo patrón que `routes/productos.py`). Este schema
    queda disponible para usarse ahí, o para un futuro endpoint
    JSON/API, sin cambiar las reglas de negocio, que siguen viviendo
    en `InventarioService`.
    """

    producto_id: int
    tipo: TipoMovimiento
    cantidad: int = Field(gt=0)
    motivo: str | None = Field(default=None, max_length=150)


class MovimientoInventarioLectura(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    producto_id: int
    tipo: TipoMovimiento
    cantidad: int
    stock_anterior: int
    stock_nuevo: int
    motivo: str | None
    usuario_id: int
    fecha_movimiento: datetime
