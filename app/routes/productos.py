import logging

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import DatabaseSession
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
        "stock_bajo": producto.stock <= producto.stock_minimo,
        "descripcion": producto.descripcion,
        "imagen_url": producto.imagen_url,
    }


@router.get("", response_class=HTMLResponse)
def mostrar_productos(
    request: Request,
    db: DatabaseSession,
):
    productos_orm = ProductoService.listar_activos(db)
    productos = [_construir_producto_dict(p) for p in productos_orm]

    categorias = sorted(
        {p["categoria"] for p in productos if p["categoria"]}
    )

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
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/crear")
def crear_producto(
    request: Request,
    db: DatabaseSession,
    nombre: str = Form(...),
    codigo_barras: str = Form(""),
    categoria: str = Form(""),
    costo_unitario: int = Form(0),
    porcentaje_ganancia: float = Form(0),
    stock: int = Form(0),
    stock_minimo: int = Form(0),
    descripcion: str = Form(""),
):
    try:
        ProductoService.crear_producto(
            db,
            nombre=nombre,
            codigo_barras=codigo_barras or None,
            categoria=categoria or "Sin categoría",
            costo_unitario=costo_unitario,
            porcentaje_ganancia=porcentaje_ganancia,
            stock=stock,
            stock_minimo=stock_minimo,
            descripcion=descripcion or None,
        )
    except IntegrityError:
        db.rollback()
        logger.warning("No se pudo crear el producto: código de barras duplicado.")

        return RedirectResponse(
            url="/productos?error=Ya existe un producto con ese código de barras.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/productos?mensaje=Producto creado correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{producto_id}/editar")
def editar_producto(
    request: Request,
    db: DatabaseSession,
    producto_id: int,
    nombre: str = Form(...),
    codigo_barras: str = Form(""),
    categoria: str = Form(""),
    costo_unitario: int = Form(0),
    porcentaje_ganancia: float = Form(0),
    stock: int = Form(0),
    stock_minimo: int = Form(0),
    descripcion: str = Form(""),
):
    try:
        ProductoService.modificar_producto(
            db,
            producto_id,
            nombre=nombre,
            codigo_barras=codigo_barras or None,
            categoria=categoria or "Sin categoría",
            costo_unitario=costo_unitario,
            porcentaje_ganancia=porcentaje_ganancia,
            stock=stock,
            stock_minimo=stock_minimo,
            descripcion=descripcion or None,
        )
    except ValueError:
        return RedirectResponse(
            url="/productos?error=Producto no encontrado.",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except IntegrityError:
        db.rollback()
        logger.warning("No se pudo editar el producto: código de barras duplicado.")

        return RedirectResponse(
            url="/productos?error=Ya existe un producto con ese código de barras.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/productos?mensaje=Producto actualizado correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{producto_id}/eliminar")
def eliminar_producto(
    request: Request,
    db: DatabaseSession,
    producto_id: int,
):
    try:
        ProductoService.desactivar_producto(db, producto_id)
    except ValueError:
        return RedirectResponse(
            url="/productos?error=Producto no encontrado.",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return RedirectResponse(
        url="/productos?mensaje=Producto eliminado correctamente.",
        status_code=status.HTTP_303_SEE_OTHER,
    )
