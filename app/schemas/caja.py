from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CajaAbrir(BaseModel):
    turno: str = Field(min_length=1, max_length=30)
    monto_inicial: int = Field(ge=0)


class CajaCerrar(BaseModel):
    efectivo_contado: int = Field(ge=0)
    observacion: str | None = Field(default=None, max_length=255)


class CajaSesionLectura(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    turno: str
    monto_inicial: int
    efectivo_contado: int | None
    monto_esperado: int | None
    diferencia: int | None
    estado: str
    fecha_apertura: datetime
    fecha_cierre: datetime | None
