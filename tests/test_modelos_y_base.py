"""M-06: los modelos y la base describen lo mismo."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import DateTime

from app.database import Base, engine


def test_no_hay_migraciones_pendientes():
    with engine.connect() as conexion:
        contexto = MigrationContext.configure(conexion, opts={"compare_type": True})
        assert compare_metadata(contexto, Base.metadata) == []


def test_toda_fecha_con_hora_lleva_zona():
    sin_zona = [
        str(columna)
        for tabla in Base.metadata.tables.values()
        for columna in tabla.columns
        if isinstance(columna.type, DateTime) and not columna.type.timezone
    ]
    assert sin_zona == []
