from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.core.errores import registrar_errores
from app.routes import (
    auth,
    dashboard,
    health,
    caja,
    productos,
    inventario,
    facturas,
    proveedores,
    clientes,
    usuarios,
    avisos,
    bodegas,
)


settings = get_settings()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Iniciando aplicación %s",
        settings.app_name,
    )

    yield

    logger.info(
        "Deteniendo aplicación %s",
        settings.app_name,
    )


app = FastAPI(
    title=settings.app_name,
    debug=settings.app_debug,
    lifespan=lifespan,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie=settings.session_cookie_name,
    max_age=settings.session_max_age,
    same_site="lax",
    https_only=settings.is_production,
)

registrar_errores(app)

app.mount(
    "/static",
    StaticFiles(directory="app/static"),
    name="static",
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(caja.router)
app.include_router(productos.router)
app.include_router(facturas.router)
app.include_router(proveedores.router)
app.include_router(inventario.router)
app.include_router(clientes.router)
app.include_router(usuarios.router)
app.include_router(avisos.router)
app.include_router(bodegas.router)


@app.get("/")
def home():
    return RedirectResponse(
        url="/dashboard",
        status_code=303,
    )
