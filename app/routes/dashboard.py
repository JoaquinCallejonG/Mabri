from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)

templates = Jinja2Templates(directory="app/templates")


def obtener_saludo() -> str:
    hora_actual = datetime.now().hour

    if hora_actual < 12:
        return "Buenos días"

    if hora_actual < 20:
        return "Buenas tardes"

    return "Buenas noches"


@router.get(
    "",
    response_class=HTMLResponse,
    name="ver_dashboard",
)
def ver_dashboard(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Renderiza el dashboard principal.

    Actualmente usa datos de demostración.
    Más adelante estos datos se obtendrán desde servicios
    y repositorios.
    """

    usuario = {
        "id": 1,
        "nombre": "Joaquín",
    }

    caja = {
        "id": 24,
        "estado": "abierta",
        "turno": "mediodía",
        "hora_apertura": "08:15",
        "usuario_nombre": "Joaquín Callejón",
        "monto_inicial": 50000,
        "cantidad_ventas": 18,
        "total_ventas": 186450,
    }

    resumen_dia = {
        "total_ventas": 286450,
        "cantidad_ventas": 31,
        "productos_vendidos": 76,
        "ticket_promedio": 9240,
        "productos_stock_bajo": 5,
    }

    metodos_pago = {
        "efectivo": 142450,
        "debito": 97000,
        "credito": 31000,
        "transferencia": 16000,
    }

    total_metodos_pago = sum(metodos_pago.values())

    productos_stock_bajo = [
        {
            "id": 4,
            "nombre": "Galletas de chocolate",
            "stock": 4,
            "stock_minimo": 6,
        },
        {
            "id": 8,
            "nombre": "Leche entera 1 L",
            "stock": 3,
            "stock_minimo": 8,
        },
        {
            "id": 12,
            "nombre": "Arroz grado 2",
            "stock": 2,
            "stock_minimo": 5,
        },
        {
            "id": 15,
            "nombre": "Detergente líquido",
            "stock": 2,
            "stock_minimo": 4,
        },
    ]

    ventas_recientes = [
        {
            "id": 1042,
            "numero": "V-001042",
            "hora": "12:48",
            "cantidad_productos": 4,
            "metodo_pago": "Efectivo",
            "total": 8590,
            "estado": "completada",
        },
        {
            "id": 1041,
            "numero": "V-001041",
            "hora": "12:36",
            "cantidad_productos": 7,
            "metodo_pago": "Débito",
            "total": 16750,
            "estado": "completada",
        },
        {
            "id": 1040,
            "numero": "V-001040",
            "hora": "12:15",
            "cantidad_productos": 2,
            "metodo_pago": "Transferencia",
            "total": 6490,
            "estado": "completada",
        },
        {
            "id": 1039,
            "numero": "V-001039",
            "hora": "11:58",
            "cantidad_productos": 1,
            "metodo_pago": "Efectivo",
            "total": 2290,
            "estado": "completada",
        },
    ]

    fecha_actual = datetime.now().strftime("%d/%m/%Y")

    return templates.TemplateResponse(
        request=request,
        name="dashboard/index.html",
        context={
            "usuario": usuario,
            "fecha_actual": fecha_actual,
            "saludo": obtener_saludo(),
            "caja": caja,
            "resumen_dia": resumen_dia,
            "metodos_pago": metodos_pago,
            "total_metodos_pago": total_metodos_pago,
            "productos_stock_bajo": productos_stock_bajo,
            "ventas_recientes": ventas_recientes,
            "mensaje": None,
            "error": None,
        },
    )