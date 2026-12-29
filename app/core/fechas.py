"""El día del almacén es el de Chile, aunque el servidor esté en otra zona."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Santiago")


def ahora() -> datetime:
    return datetime.now(ZONA)


def hoy() -> date:
    return ahora().date()


def limites_del_dia(dia: date) -> tuple[datetime, datetime]:
    """Desde las 00:00 inclusive hasta las 00:00 del día siguiente."""
    return (
        datetime.combine(dia, time.min, ZONA),
        datetime.combine(dia + timedelta(days=1), time.min, ZONA),
    )
