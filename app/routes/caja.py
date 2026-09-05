import json
import logging

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.services.caja_service import CajaService
from app.services.producto_service import ProductoService
from app.services.venta_service import VentaService
from app.templates_config import templates


router = APIRouter(prefix="/caja", tags=["Caja"])

logger = logging.getLogger(__name__)


def _construir_producto_dict(producto) -> dict:
    return {
        "id": producto.id,
        "nombre": producto.nombre,
        "precio_venta": producto.precio,
        "stock": producto.stock,
        "codigo": producto.codigo_barras or "",
    }


@router.get("", response_class=HTMLResponse)
def ver_caja(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    sesion = CajaService.obtener_sesion_abierta(db)

    productos_orm = ProductoService.listar_activos(db)
    productos = [_construir_producto_dict(p) for p in productos_orm]

    caja = None
    resumen_turno: dict = {}

    if sesion is not None:
        resumen_turno = CajaService.obtener_resumen_turno(db, sesion)

        caja = {
            "id": sesion.id,
            "estado": sesion.estado,
            "turno": sesion.turno,
            "fecha_apertura": sesion.fecha_apertura.strftime("%d/%m/%Y"),
            "hora_apertura": sesion.fecha_apertura.strftime("%H:%M"),
            "monto_inicial": sesion.monto_inicial,
            "usuario_nombre": usuario_actual.nombre,
            "cantidad_ventas": resumen_turno.get("cantidad_ventas", 0),
            "total_ventas": resumen_turno.get("total_ventas", 0),
        }

    # El catálogo se envía siempre, incluso vacío: la plantilla ya
    # tiene un estado vacío ("No existen productos disponibles").
    return templates.TemplateResponse(
        request=request,
        name="caja/index.html",
        context={
            "usuario": {"nombre": usuario_actual.nombre},
            "caja": caja,
            "resumen_turno": resumen_turno,
            "productos": productos,
            "productos_venta": [],
            "metodos_pago": [
                "efectivo",
                "debito",
                "credito",
                "transferencia",
            ],
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/abrir")
def abrir_caja(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    turno: str = Form(...),
    monto_inicial: int = Form(...),
):
    try:
        CajaService.abrir_caja(
            db,
            turno=turno,
            monto_inicial=monto_inicial,
            usuario_id=usuario_actual.id,
        )
    except ValueError as error:
        logger.warning("No se pudo abrir la caja: %s", error)

        return RedirectResponse(
            url=f"/caja?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/caja?mensaje=Caja abierta correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/ventas")
def registrar_venta(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    productos_json: str = Form(...),
    descuento: int = Form(0),
    metodo_pago: str = Form(...),
    monto_recibido: int | None = Form(None),
):
    try:
        items = json.loads(productos_json)
    except (TypeError, ValueError):
        return RedirectResponse(
            url="/caja?error=El carrito llegó con un formato inválido.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    try:
        venta = VentaService.crear_venta(
            db,
            items=items,
            metodo_pago=metodo_pago,
            usuario_id=usuario_actual.id,
            descuento=descuento,
            monto_recibido=monto_recibido,
        )
    except ValueError as error:
        db.rollback()
        logger.warning("No se pudo registrar la venta: %s", error)

        return RedirectResponse(
            url=f"/caja?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=(
            "/caja?mensaje=Venta registrada correctamente. "
            f"Boleta N° {venta.numero_boleta}."
        ),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/ventas/{venta_id}/anular")
def anular_venta(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    venta_id: int,
    motivo: str | None = Form(None),
):
    try:
        venta = VentaService.anular_venta(
            db,
            venta_id=venta_id,
            usuario_id=usuario_actual.id,
            motivo=motivo or None,
        )
    except ValueError as error:
        db.rollback()
        logger.warning("No se pudo anular la venta #%s: %s", venta_id, error)

        return RedirectResponse(
            url=f"/caja?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url=(
            f"/caja?mensaje=Venta (boleta N° {venta.numero_boleta}) "
            "anulada correctamente."
        ),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/cerrar")
def cerrar_caja(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    monto_cierre: int = Form(...),
    observacion: str | None = Form(None),
):
    """
    Nota: el input del modal en la plantilla actual se llama
    `monto_cierre` (no `efectivo_contado`, como tenía la ruta
    original). Alineo el nombre del parámetro con lo que la vista ya
    envía, en vez de tocar el HTML.
    """

    try:
        _, diferencia = CajaService.cerrar_caja(
            db,
            efectivo_contado=monto_cierre,
            usuario_id=usuario_actual.id,
            observacion=observacion or None,
        )
    except ValueError as error:
        logger.warning("No se pudo cerrar la caja: %s", error)

        return RedirectResponse(
            url=f"/caja?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    signo = "+" if diferencia >= 0 else ""

    return RedirectResponse(
        url=(
            "/caja?mensaje=Caja cerrada correctamente. "
            f"Diferencia: {signo}${diferencia}."
        ),
        status_code=status.HTTP_303_SEE_OTHER,
    )
