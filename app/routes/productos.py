import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.core.dependencies import DatabaseSession, SoloAdministrador, UsuarioActual
from app.core.respuestas import volver
from app.services.caja_service import pesos
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService
from app.templates_config import templates


router = APIRouter(
    prefix="/productos",
    tags=["productos"],
)

logger = logging.getLogger(__name__)


def _construir_producto_dict(producto) -> dict:
    """
    Convierte el modelo SQLAlchemy Producto en el diccionario
    que espera la plantilla productos/index.html.
    """

    return {
        "id": producto.id,
        "nombre": producto.nombre,
        "codigo_barras": producto.codigo_barras,
        "categoria": producto.categoria,
        "costo_unitario": producto.costo_unitario,
        "porcentaje_ganancia": float(producto.porcentaje_ganancia),
        "precio": producto.precio,
        "stock": producto.stock,
        "stock_minimo": producto.stock_minimo,
        "estado_stock": InventarioService.estado_stock(producto),
        "descripcion": producto.descripcion,
        "imagen_url": producto.imagen_url,
    }


@router.get("", response_class=HTMLResponse)
def mostrar_productos(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    productos_orm = ProductoService.listar_activos(db)
    productos = [_construir_producto_dict(p) for p in productos_orm]

    categorias = sorted(
        {p["categoria"] for p in productos if p["categoria"]}
    )

    return templates.TemplateResponse(
        request=request,
        name="productos/index.html",
        context={
            "usuario": usuario_actual,
            "resumen": InventarioService.resumir_stock(productos_orm),
            "productos": productos,
            "categorias": categorias,
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/crear")
def crear_producto(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    nombre: str = Form(""),
    codigo_barras: str = Form(""),
    categoria: str = Form(""),
    costo_unitario: int = Form(0),
    porcentaje_ganancia: float = Form(0),
    stock: int = Form(0),
    stock_minimo: int = Form(0),
    descripcion: str = Form(""),
):
    try:
        producto = ProductoService.crear_producto(
            db,
            nombre=nombre,
            codigo_barras=codigo_barras,
            categoria=categoria,
            costo_unitario=costo_unitario,
            porcentaje_ganancia=porcentaje_ganancia,
            stock=stock,
            stock_minimo=stock_minimo,
            descripcion=descripcion or None,
            usuario_id=usuario_actual.id,
        )
    except ValueError as error:
        db.rollback()
        logger.warning("No se pudo crear el producto: %s", error)
        return volver("/productos", error=str(error))

    return volver(
        "/productos", mensaje=f"{producto.nombre} creado. Se vende a {pesos(producto.precio)}."
    )


@router.post("/{producto_id}/editar")
def editar_producto(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    producto_id: int,
    nombre: str = Form(""),
    codigo_barras: str = Form(""),
    categoria: str = Form(""),
    costo_unitario: int = Form(0),
    porcentaje_ganancia: float = Form(0),
    stock_minimo: int = Form(0),
    descripcion: str = Form(""),
):
    """El stock no se recibe: solo cambia desde Inventario, con movimiento."""
    try:
        ProductoService.modificar_producto(
            db,
            producto_id,
            nombre=nombre,
            codigo_barras=codigo_barras,
            categoria=categoria,
            costo_unitario=costo_unitario,
            porcentaje_ganancia=porcentaje_ganancia,
            stock_minimo=stock_minimo,
            descripcion=descripcion or None,
        )
    except ValueError as error:
        db.rollback()
        logger.warning("No se pudo editar el producto: %s", error)
        return volver("/productos", error=str(error))

    return volver("/productos", mensaje="Producto actualizado correctamente.")


@router.post("/{producto_id}/eliminar")
def eliminar_producto(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    producto_id: int,
):
    try:
        ProductoService.desactivar_producto(db, producto_id)
    except ValueError as error:
        return volver("/productos", error=str(error))

    return volver("/productos", mensaje="Producto eliminado del catálogo.")
