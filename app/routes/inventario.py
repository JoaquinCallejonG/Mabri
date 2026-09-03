import logging

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.repositories.usuario_repository import UsuarioRepository
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService
from app.templates_config import templates


router = APIRouter(
    prefix="/inventario",
    tags=["inventario"],
)

logger = logging.getLogger(__name__)


def _construir_producto_dict(producto) -> dict:
    """
    Convierte el modelo SQLAlchemy Producto en el diccionario que
    espera la plantilla inventario/index.html (misma idea que
    `_construir_producto_dict` en routes/productos.py).
    """

    return {
        "id": producto.id,
        "nombre": producto.nombre,
        "codigo_barras": producto.codigo_barras,
        "categoria": producto.categoria,
        "stock": producto.stock,
        "stock_minimo": producto.stock_minimo,
    }


def _construir_movimiento_dict(
    movimiento,
    productos_por_id: dict,
    usuarios_por_id: dict,
) -> dict:
    producto = productos_por_id.get(movimiento.producto_id)
    usuario = usuarios_por_id.get(movimiento.usuario_id)

    return {
        "id": movimiento.id,
        "fecha": movimiento.fecha_movimiento.strftime("%Y-%m-%d %H:%M"),
        "producto": (
            producto.nombre
            if producto is not None
            else f"Producto #{movimiento.producto_id}"
        ),
        "tipo": movimiento.tipo,
        "cantidad": movimiento.cantidad,
        "stock_anterior": movimiento.stock_anterior,
        "stock_nuevo": movimiento.stock_nuevo,
        "motivo": movimiento.motivo or "",
        "usuario": (
            usuario.nombre
            if usuario is not None
            else f"Usuario #{movimiento.usuario_id}"
        ),
    }


@router.get("", response_class=HTMLResponse)
def mostrar_inventario(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    productos_orm = ProductoService.listar_activos(db)
    productos = [_construir_producto_dict(p) for p in productos_orm]
    productos_por_id = {p.id: p for p in productos_orm}

    movimientos_orm = InventarioService.listar_movimientos(db, limite=20)

    usuarios_ids = {m.usuario_id for m in movimientos_orm}
    usuarios_por_id = {
        usuario_id: UsuarioRepository.buscar_por_id(db, usuario_id)
        for usuario_id in usuarios_ids
    }

    movimientos = [
        _construir_movimiento_dict(m, productos_por_id, usuarios_por_id)
        for m in movimientos_orm
    ]

    resumen = {
        "productos": len(productos),
        "unidades": sum(p["stock"] for p in productos),
        "stock_bajo": sum(
            1
            for p in productos
            if 0 < p["stock"] <= p["stock_minimo"]
        ),
        "sin_stock": sum(1 for p in productos if p["stock"] == 0),
    }

    return templates.TemplateResponse(
        request=request,
        name="inventario/index.html",
        context={
            "usuario": {"nombre": usuario_actual.nombre},
            "productos": productos,
            "movimientos": movimientos,
            "resumen": resumen,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/movimientos/crear")
def crear_movimiento(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    producto_id: int = Form(...),
    tipo: str = Form(...),
    cantidad: int = Form(...),
    motivo: str = Form(""),
    observaciones: str = Form(""),
):
    """
    Registra un movimiento de inventario (entrada/salida/ajuste) y
    actualiza el stock del producto en una sola transacción.

    El formulario actual (inventario.js, `data-demo-movement-form`)
    envía `producto_id`, `tipo`, `cantidad`, `motivo` y
    `observaciones` a este mismo endpoint
    (`/inventario/movimientos/crear`) — no hace falta tocar la vista
    ni el JS para esta primera versión.
    """

    motivo_final = motivo
    if observaciones:
        motivo_final = (
            f"{motivo} — {observaciones}" if motivo else observaciones
        )

    try:
        InventarioService.registrar_movimiento(
            db,
            producto_id=producto_id,
            tipo=tipo,
            cantidad=cantidad,
            usuario_id=usuario_actual.id,
            motivo=motivo_final or None,
        )
    except ValueError as error:
        db.rollback()
        logger.warning("No se pudo registrar el movimiento: %s", error)

        return RedirectResponse(
            url=f"/inventario?error={error}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/inventario?mensaje=Movimiento registrado correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )
