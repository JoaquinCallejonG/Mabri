from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates


router = APIRouter(
    prefix="/inventario",
    tags=["inventario"],
)

templates = Jinja2Templates(directory="app/templates")


@router.get("", response_class=HTMLResponse)
async def mostrar_inventario(request: Request):
    """
    Vista temporal del módulo de inventario.
    """

    productos = [
        {
            "id": 1,
            "nombre": "Bebida Coca-Cola 1.5 L",
            "codigo_barras": "7801610001234",
            "categoria": "Bebidas",
            "stock": 18,
            "stock_minimo": 6,
        },
        {
            "id": 2,
            "nombre": "Pan de molde",
            "codigo_barras": "7801234567890",
            "categoria": "Panadería",
            "stock": 4,
            "stock_minimo": 5,
        },
        {
            "id": 3,
            "nombre": "Leche entera 1 L",
            "codigo_barras": "7809876543210",
            "categoria": "Lácteos",
            "stock": 0,
            "stock_minimo": 8,
        },
    ]

    movimientos = [
        {
            "id": 1,
            "fecha": "2026-07-28 09:30",
            "producto": "Bebida Coca-Cola 1.5 L",
            "tipo": "entrada",
            "cantidad": 12,
            "stock_anterior": 6,
            "stock_nuevo": 18,
            "motivo": "Compra a proveedor",
            "usuario": "Joaquín",
        },
        {
            "id": 2,
            "fecha": "2026-07-28 11:10",
            "producto": "Pan de molde",
            "tipo": "salida",
            "cantidad": 2,
            "stock_anterior": 6,
            "stock_nuevo": 4,
            "motivo": "Merma",
            "usuario": "Joaquín",
        },
        {
            "id": 3,
            "fecha": "2026-07-28 12:45",
            "producto": "Leche entera 1 L",
            "tipo": "ajuste",
            "cantidad": 3,
            "stock_anterior": 3,
            "stock_nuevo": 0,
            "motivo": "Corrección de inventario",
            "usuario": "Joaquín",
        },
    ]

    resumen = {
        "productos": len(productos),
        "unidades": sum(producto["stock"] for producto in productos),
        "stock_bajo": sum(
            1
            for producto in productos
            if 0 < producto["stock"] <= producto["stock_minimo"]
        ),
        "sin_stock": sum(
            1
            for producto in productos
            if producto["stock"] == 0
        ),
    }

    usuario = {
        "nombre": "Joaquín",
    }

    return templates.TemplateResponse(
        request=request,
        name="inventario/index.html",
        context={
            "usuario": usuario,
            "productos": productos,
            "movimientos": movimientos,
            "resumen": resumen,
        },
    )