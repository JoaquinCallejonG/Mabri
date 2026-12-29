"""Todo error llega a la persona como un aviso en español, nunca como texto técnico."""

import logging
import re
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.exc import DataError, OperationalError

from app.core.respuestas import volver

logger = logging.getLogger(__name__)

DATO_IMPOSIBLE = (
    "Hay un dato que no se puede guardar: un número demasiado grande o un texto "
    "demasiado largo. No se guardó nada."
)

PAGINA = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mabri POS</title>
<body style="font-family:system-ui,sans-serif;max-width:32rem;margin:15vh auto;padding:0 1rem">
<h1>{titulo}</h1><p>{texto}</p><p><a href="/dashboard">Volver al inicio</a></p></body></html>"""


def _pantalla(request: Request) -> str | None:
    """La pantalla de Mabri desde donde se envió el formulario."""
    origen = urlsplit(request.headers.get("referer", ""))
    if origen.netloc == request.url.netloc and re.fullmatch(
        r"/[a-z]+(/[0-9]+)?", origen.path
    ):
        return origen.path
    # Sin origen: "/caja/ventas" vuelve a "/caja".
    modulo = re.match(r"/(caja|productos|inventario|facturas|proveedores|clientes"
                      r"|usuarios|bodegas)/", request.url.path)
    return modulo.group(0).rstrip("/") if modulo else None


def _responder(request: Request, codigo: int, titulo: str, texto: str):
    if request.method == "POST":
        if pantalla := _pantalla(request):
            return volver(pantalla, error=texto)
    elif "text/html" not in request.headers.get("accept", ""):
        return JSONResponse({"error": texto}, status_code=codigo)
    return HTMLResponse(PAGINA.format(titulo=titulo, texto=texto), status_code=codigo)


def registrar_errores(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    def dato_invalido(request: Request, error: RequestValidationError):
        campos = sorted({str(e["loc"][-1]).replace("_", " ") for e in error.errors()})
        logger.warning("Datos inválidos en %s: %s", request.url.path, campos)
        if request.method == "GET":
            return _responder(request, 404, "No existe", "Esa dirección no existe en Mabri.")
        return _responder(
            request, 422, "Revisa los datos",
            f"Falta un dato o no es válido: {', '.join(campos)}. No se guardó nada.",
        )

    @app.exception_handler(DataError)
    def dato_imposible(request: Request, error: DataError):
        # `orig` no incluye los valores enviados: no quedan datos en el registro.
        logger.warning("Dato imposible en %s: %s", request.url.path, error.orig)
        return _responder(request, 422, "Revisa los datos", DATO_IMPOSIBLE)

    @app.exception_handler(OperationalError)
    def sin_base(request: Request, error: OperationalError):
        # No se redirige: la otra pantalla tampoco cargaría.
        logger.error("Sin conexión con la base: %s", error.orig)
        texto = ("Mabri no logra comunicarse con la base de datos. Espera un momento "
                 "y revisa si lo último quedó guardado antes de repetirlo.")
        if "text/html" not in request.headers.get("accept", ""):
            return JSONResponse({"error": texto}, status_code=503)
        return HTMLResponse(PAGINA.format(titulo="Sin conexión", texto=texto), 503)

    @app.exception_handler(Exception)
    def inesperado(request: Request, error: Exception):
        # Starlette deja el detalle completo en el registro del servidor.
        return HTMLResponse(
            PAGINA.format(
                titulo="Algo falló en Mabri",
                texto="Revisa si lo último quedó guardado antes de repetirlo.",
            ),
            500,
        )
