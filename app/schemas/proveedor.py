from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


EstadoProveedor = Literal["activo", "inactivo"]


class ProveedorCrear(BaseModel):
    rut: str = Field(min_length=1, max_length=20)
    nombre: str = Field(min_length=1, max_length=150)
    codigo_interno: str | None = Field(default=None, max_length=10)
    direccion: str | None = Field(default=None, max_length=250)
    email: str | None = Field(default=None, max_length=150)
    telefono: str | None = Field(default=None, max_length=50)
    descripcion: str | None = None


class ProveedorLectura(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo_interno: str | None
    rut: str
    nombre: str
    direccion: str | None
    email: str | None
    telefono: str | None
    descripcion: str | None
    estado: EstadoProveedor
    created_at: datetime
