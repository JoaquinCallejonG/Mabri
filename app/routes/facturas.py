from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates


router = APIRouter(
    prefix="/facturas",
    tags=["facturas"],
)

templates = Jinja2Templates(directory="app/templates")


@router.get("", response_class=HTMLResponse)
async def mostrar_facturas(request: Request):
    """
    Vista temporal del módulo de facturas.

    Más adelante reemplazaremos estos datos de demostración
    por consultas a PostgreSQL mediante SQLAlchemy.
    """

    facturas = [
        {
            "id": 1,
            "proveedor": "Distribuidora Central",
            "rut_proveedor": "76.123.456-7",
            "numero_factura": "15482",
            "fecha_emision": "2026-07-20",
            "fecha_vencimiento": "2026-08-20",
            "monto_neto": 100000,
            "iva": 19000,
            "monto_total": 119000,
            "estado": "pendiente",
            "archivo_nombre": "factura_15482.pdf",
        },
        {
            "id": 2,
            "proveedor": "Comercial Los Andes",
            "rut_proveedor": "77.987.654-3",
            "numero_factura": "8841",
            "fecha_emision": "2026-07-22",
            "fecha_vencimiento": "2026-07-30",
            "monto_neto": 56000,
            "iva": 10640,
            "monto_total": 66640,
            "estado": "pagada",
            "archivo_nombre": "factura_8841.pdf",
        },
        {
            "id": 3,
            "proveedor": "Alimentos del Sur",
            "rut_proveedor": "78.321.654-1",
            "numero_factura": "22105",
            "fecha_emision": "2026-07-24",
            "fecha_vencimiento": "2026-07-27",
            "monto_neto": 85000,
            "iva": 16150,
            "monto_total": 101150,
            "estado": "vencida",
            "archivo_nombre": None,
        },
    ]

    resumen = {
        "cantidad_facturas": len(facturas),
        "total_neto": sum(factura["monto_neto"] for factura in facturas),
        "total_iva": sum(factura["iva"] for factura in facturas),
        "total_facturado": sum(
            factura["monto_total"]
            for factura in facturas
        ),
        "pendientes": sum(
            1
            for factura in facturas
            if factura["estado"] == "pendiente"
        ),
    }

    usuario = {
        "nombre": "Joaquín",
        "permisos": [
            "dashboard.ver",
            "caja.ver",
            "productos.ver",
            "facturas.ver",
            "inventario.ver",
        ],
    }

    return templates.TemplateResponse(
        request=request,
        name="facturas/index.html",
        context={
            "usuario": usuario,
            "facturas": facturas,
            "resumen": resumen,
        },
    )