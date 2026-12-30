import json
import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.dependencies import DatabaseSession, SoloAdministrador, UsuarioActual
from app.core.respuestas import volver
from app.repositories.usuario_repository import UsuarioRepository
from app.repositories.venta_repository import VentaRepository
from app.services.caja_service import CATEGORIAS, MAX_MONTO, CajaService, pesos
from app.services.cliente_service import ClienteService
from app.services.producto_service import ProductoService
from app.services.venta_service import VentaService
from app.templates_config import templates


router = APIRouter(prefix="/caja", tags=["Caja"])

logger = logging.getLogger(__name__)

# Mayor número que cabe en la columna `numero_boleta`.
MAX_BOLETA = 2_147_483_647


def _volver(**aviso: str) -> RedirectResponse:
    return volver("/caja", **aviso)


def _rechazar(db, accion: str, error: ValueError) -> RedirectResponse:
    db.rollback()
    logger.warning("No se pudo %s: %s", accion, error)
    return _volver(error=str(error))


def _mensaje_venta(venta) -> str:
    mensaje = f"Venta registrada. Boleta N° {venta.numero_boleta}."
    if venta.monto_recibido is not None:
        mensaje += f" Vuelto: {pesos(venta.monto_recibido - venta.total)}."
    return mensaje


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
    boleta: str | None = None,
):
    sesion = CajaService.obtener_sesion_abierta(db)

    productos_orm = ProductoService.listar_activos(db)
    productos = [_construir_producto_dict(p) for p in productos_orm]

    caja = None
    resumen_turno: dict = {}
    ultimo_cierre = None
    ventas_turno: list[dict] = []
    movimientos: list[dict] = []
    venta_buscada = None
    error = request.query_params.get("error")

    if sesion is None:
        ultimo_cierre = CajaService.obtener_ultimo_cierre(db)
    else:
        resumen_turno = CajaService.obtener_resumen_turno(db, sesion)
        ventas_turno = VentaService.listar_turno(db, sesion.id)
        movimientos = CajaService.listar_movimientos(db, sesion)

        if boleta:
            numero = boleta.strip()
            if numero.isascii() and numero.isdigit() and int(numero) <= MAX_BOLETA:
                venta_buscada = VentaService.buscar_boleta(db, int(numero))
            if venta_buscada is None:
                error = f"No existe la boleta N° {numero}."

        caja = {
            "id": sesion.id,
            "estado": sesion.estado,
            "turno": sesion.turno,
            "fecha_apertura": sesion.fecha_apertura.strftime("%d/%m/%Y"),
            "hora_apertura": sesion.fecha_apertura.strftime("%H:%M"),
            "monto_inicial": sesion.monto_inicial,
            "usuario_nombre": UsuarioRepository.buscar_por_id(
                db, sesion.usuario_apertura_id
            ).nombre,
            "cantidad_ventas": resumen_turno.get("cantidad_ventas", 0),
            "total_ventas": resumen_turno.get("total_ventas", 0),
        }

    # El catálogo se envía siempre, incluso vacío: la plantilla ya
    # tiene un estado vacío ("No existen productos disponibles").
    return templates.TemplateResponse(
        request=request,
        name="caja/index.html",
        context={
            "usuario": usuario_actual,
            "caja": caja,
            "ultimo_cierre": ultimo_cierre,
            "resumen_turno": resumen_turno,
            "ventas_turno": ventas_turno,
            "venta_buscada": venta_buscada,
            "boleta": boleta or "",
            "movimientos": movimientos,
            "categorias": CATEGORIAS,
            "max_monto": MAX_MONTO,
            "productos": productos,
            "clientes": ClienteService.listar_activos(db),
            "mensaje": request.query_params.get("mensaje"),
            "error": error,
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
        return _rechazar(db, "abrir la caja", error)

    return _volver(mensaje="Caja abierta correctamente.")


@router.post("/ventas")
def registrar_venta(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    productos_json: str = Form(...),
    metodo_pago: str = Form(...),
    monto_recibido: int | None = Form(None),
    cliente_id: int | None = Form(None),
    total: int | None = Form(None),
    clave_cobro: str | None = Form(None),
):
    try:
        items = json.loads(productos_json)
    except (TypeError, ValueError):
        return _volver(error="El carrito llegó con un formato inválido.")

    try:
        venta = VentaService.crear_venta(
            db,
            items=items,
            metodo_pago=metodo_pago,
            usuario_id=usuario_actual.id,
            total_mostrado=total,
            clave_cobro=clave_cobro,
            monto_recibido=monto_recibido,
            cliente_id=cliente_id,
        )
    except ValueError as error:
        return _rechazar(db, "registrar la venta", error)

    cobro = {"cobro": venta.clave_cobro} if venta.clave_cobro else {}
    return _volver(mensaje=_mensaje_venta(venta), **cobro)


@router.get("/cobros/{clave_cobro}")
def consultar_cobro(
    db: DatabaseSession, usuario_actual: UsuarioActual, clave_cobro: str
):
    """Tras un corte de internet, la pantalla pregunta si el cobro quedó guardado."""
    venta = VentaRepository.obtener_por_clave(db, clave_cobro)
    if venta is None:
        return {"registrada": False}
    return {"registrada": True, "mensaje": _mensaje_venta(venta)}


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
            motivo=motivo or "",
            solo_turno_actual=usuario_actual.rol != "administrador",
        )
    except ValueError as error:
        return _rechazar(db, f"anular la venta #{venta_id}", error)

    mensaje = f"Boleta N° {venta.numero_boleta} anulada. El stock volvió al inventario."
    if venta.metodo_pago == "efectivo":
        mensaje += f" Devuelve {pesos(venta.total)} en efectivo."

    return _volver(mensaje=mensaje)


@router.post("/movimientos")
def registrar_movimiento(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    tipo: str = Form(...),
    monto: int = Form(...),
    categoria: str = Form(""),
    descripcion: str = Form(""),
    repetir: bool = Form(False),
):
    try:
        movimiento = CajaService.registrar_movimiento(
            db,
            tipo=tipo,
            monto=monto,
            categoria=categoria,
            descripcion=descripcion,
            repetir=repetir,
            usuario_id=usuario_actual.id,
        )
    except ValueError as error:
        return _rechazar(db, "registrar el movimiento", error)

    nombre = "Retiro" if tipo == "RETIRO" else "Ingreso"
    return _volver(
        mensaje=f"{nombre} de {pesos(abs(movimiento.monto))} registrado: "
        f"{movimiento.descripcion}."
    )


@router.post("/cerrar")
def cerrar_caja(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    monto_cierre: int = Form(...),
    observacion: str | None = Form(None),
):
    try:
        _, diferencia = CajaService.cerrar_caja(
            db,
            efectivo_contado=monto_cierre,
            usuario_id=usuario_actual.id,
            observacion=observacion,
        )
    except ValueError as error:
        return _rechazar(db, "cerrar la caja", error)

    if diferencia == 0:
        cuadre = "La caja cuadró."
    else:
        cuadre = (
            f"Diferencia: {'faltan' if diferencia < 0 else 'sobran'} "
            f"{pesos(abs(diferencia))}."
        )

    return _volver(mensaje=f"Caja cerrada. {cuadre}")


@router.get("/cierres", response_class=HTMLResponse)
def ver_cierres(
    request: Request,
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    antes_de: int | None = None,
):
    return templates.TemplateResponse(
        request=request,
        name="caja/cierres.html",
        context={
            "usuario": usuario_actual,
            "antes_de": antes_de,
            "error": request.query_params.get("error"),
            **CajaService.listar_cierres(db, antes_de),
        },
    )


@router.get("/cierres/{sesion_id}", response_class=HTMLResponse)
def ver_cierre(
    request: Request,
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    sesion_id: int,
):
    try:
        cierre = CajaService.obtener_cierre(db, sesion_id)
    except ValueError as error:
        return volver("/caja/cierres", error=str(error))

    return templates.TemplateResponse(
        request=request,
        name="caja/cierre.html",
        context={
            "usuario": usuario_actual,
            "ventas": VentaService.listar_turno(db, sesion_id),
            **cierre,
        },
    )
