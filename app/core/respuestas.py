"""Volver a una pantalla con un aviso arriba."""

from urllib.parse import urlencode

from fastapi import status
from fastapi.responses import RedirectResponse


def volver(ruta: str, **aviso: str) -> RedirectResponse:
    """volver("/clientes", mensaje="Listo."). urlencode cuida # & y +."""
    return RedirectResponse(
        url=f"{ruta}?{urlencode(aviso)}" if aviso else ruta,
        status_code=status.HTTP_303_SEE_OTHER,
    )
