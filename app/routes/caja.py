from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db


router = APIRouter(
    prefix="/caja",
    tags=["Caja"],
)

templates = Jinja2Templates(directory="app/templates")


@router.get("", response_class=HTMLResponse)
def ver_caja(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Renderiza la vista principal de caja.

    Actualmente utiliza datos de demostración.
    Posteriormente estos datos serán obtenidos mediante
    servicios y repositorios.
    """

    usuario = {
        "id": 1,
        "nombre": "Joaquín Callejón",
    }

    caja = {
        "id": 24,
        "estado": "abierta",
        "turno": "mediodía",
        "fecha_apertura": "27/07/2026",
        "hora_apertura": "08:15",
        "monto_inicial": 50000,
        "usuario_nombre": usuario["nombre"],
    }

    resumen_turno = {
        "cantidad_ventas": 18,
        "total_ventas": 186450,
        "total_efectivo": 92450,
        "total_debito": 67000,
        "total_credito": 19000,
        "total_transferencia": 8000,
        "egresos": 0,
        "ingresos_adicionales": 0,
    }

    productos_frecuentes = [
        {
            "id": 1,
            "nombre": "Bebida Coca-Cola 1,5 L",
            "precio_venta": 2290,
            "stock": 18,
            "codigo": "7801610000001",
        },
        {
            "id": 2,
            "nombre": "Pan molde integral",
            "precio_venta": 2490,
            "stock": 9,
            "codigo": "7801620000002",
        },
        {
            "id": 3,
            "nombre": "Leche entera 1 L",
            "precio_venta": 1290,
            "stock": 24,
            "codigo": "7801630000003",
        },
        {
            "id": 4,
            "nombre": "Galletas de chocolate",
            "precio_venta": 990,
            "stock": 4,
            "codigo": "7801640000004",
        },
    ]

    return templates.TemplateResponse(
        request=request,
        name="caja/index.html",
        context={
            "usuario": usuario,
            "caja": caja,
            "resumen_turno": resumen_turno,
            "productos_frecuentes": productos_frecuentes,
            "productos_venta": [],
            "metodos_pago": [
                "efectivo",
                "debito",
                "credito",
                "transferencia",
            ],
            "mensaje": None,
            "error": None,
        },
    )


@router.post("/abrir")
def abrir_caja(
    turno: str = Form(...),
    monto_inicial: int = Form(...),
    db: Session = Depends(get_db),
):
    """
    Abre una caja.

    Pendiente:
    - Validar que no exista otra caja abierta.
    - Validar el turno.
    - Obtener el usuario autenticado.
    - Guardar la fecha y hora de apertura.
    - Guardar el monto inicial.
    """

    print(
        {
            "turno": turno,
            "monto_inicial": monto_inicial,
        }
    )

    return RedirectResponse(
        url="/caja",
        status_code=303,
    )


@router.post("/ventas")
def registrar_venta(
    productos_json: str = Form(...),
    subtotal: int = Form(...),
    descuento: int = Form(0),
    total: int = Form(...),
    metodo_pago: str = Form(...),
    monto_recibido: int | None = Form(None),
    db: Session = Depends(get_db),
):
    """
    Registra una venta.

    Pendiente:
    - Validar que exista una caja abierta.
    - Convertir productos_json.
    - Consultar los productos reales en PostgreSQL.
    - Validar precios.
    - Validar stock.
    - Registrar la venta.
    - Registrar el detalle de venta.
    - Descontar inventario.
    - Registrar el pago.
    - Generar el número de venta.
    """

    print(
        {
            "productos_json": productos_json,
            "subtotal": subtotal,
            "descuento": descuento,
            "total": total,
            "metodo_pago": metodo_pago,
            "monto_recibido": monto_recibido,
        }
    )

    return RedirectResponse(
        url="/caja",
        status_code=303,
    )


@router.post("/cerrar")
def cerrar_caja(
    efectivo_contado: int = Form(...),
    observacion: str | None = Form(None),
    db: Session = Depends(get_db),
):
    """
    Cierra una caja.

    Pendiente:
    - Obtener la caja activa.
    - Recalcular los totales desde PostgreSQL.
    - Calcular el efectivo esperado.
    - Calcular la diferencia.
    - Registrar el cierre.
    - Cambiar el estado de la caja.
    """

    print(
        {
            "efectivo_contado": efectivo_contado,
            "observacion": observacion,
        }
    )

    return RedirectResponse(
        url="/caja",
        status_code=303,
    )