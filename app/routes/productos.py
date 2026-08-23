from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates


router = APIRouter(
    prefix="/productos",
    tags=["productos"],
)

templates = Jinja2Templates(directory="app/templates")


@router.get("", response_class=HTMLResponse)
async def mostrar_productos(request: Request):
    """
    Vista temporal del módulo de productos.

    Los datos son de demostración hasta conectar PostgreSQL.
    """

    productos = [
        {
            "id": 1,
            "nombre": "Bebida Coca-Cola 1.5 L",
            "codigo_barras": "7801610001234",
            "categoria": "Bebidas",
            "categoria_id": 1,
            "precio": 2290,
            "stock": 18,
            "stock_minimo": 6,
            "stock_bajo": False,
            "descripcion": "Bebida gaseosa retornable.",
            "imagen_url": None,
        },
        {
            "id": 2,
            "nombre": "Pan de molde",
            "codigo_barras": "7801234567890",
            "categoria": "Panadería",
            "categoria_id": 2,
            "precio": 1990,
            "stock": 4,
            "stock_minimo": 5,
            "stock_bajo": True,
            "descripcion": "Pan de molde tradicional.",
            "imagen_url": None,
        },
        {
            "id": 3,
            "nombre": "Leche entera 1 L",
            "codigo_barras": "7809876543210",
            "categoria": "Lácteos",
            "categoria_id": 3,
            "precio": 1190,
            "stock": 0,
            "stock_minimo": 8,
            "stock_bajo": True,
            "descripcion": "Leche entera en caja.",
            "imagen_url": None,
        },
    ]

    categorias = [
        {
            "id": 1,
            "nombre": "Bebidas",
        },
        {
            "id": 2,
            "nombre": "Panadería",
        },
        {
            "id": 3,
            "nombre": "Lácteos",
        },
    ]

    usuario = {
        "nombre": "Joaquín",
        "permisos": [],
    }

    return templates.TemplateResponse(
        request=request,
        name="productos/index.html",
        context={
            "usuario": usuario,
            "productos": productos,
            "categorias": categorias,
        },
    )