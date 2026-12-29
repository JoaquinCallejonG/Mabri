from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.core.dependencies import DatabaseSession, SoloAdministrador, UsuarioActual
from app.core.fechas import ZONA
from app.core.respuestas import volver
from app.repositories.bodega_repository import BodegaRepository
from app.repositories.producto_repository import ProductoRepository
from app.services.bodega_service import BodegaService
from app.services.producto_service import ProductoService
from app.templates_config import templates


router = APIRouter(prefix="/bodegas", tags=["bodegas"])


@router.get("", response_class=HTMLResponse)
def mostrar_bodegas(request: Request, db: DatabaseSession, usuario_actual: UsuarioActual):
    bodegas = BodegaService.listar(db)
    guardado = BodegaRepository.existencias(db)
    movimientos = BodegaRepository.listar_movimientos(db)
    activos = ProductoService.listar_activos(db)

    productos = ProductoRepository.por_ids(
        db,
        {producto_id for _, producto_id in guardado}
        | {movimiento.producto_id for movimiento in movimientos},
    )
    productos |= {producto.id: producto for producto in activos}
    nombres = {bodega.id: bodega.nombre for bodega in bodegas}

    en_bodegas: dict[int, dict[int, int]] = {}
    totales = {bodega.id: 0 for bodega in bodegas}
    for (bodega_id, producto_id), unidades in guardado.items():
        en_bodegas.setdefault(producto_id, {})[bodega_id] = unidades
        totales[bodega_id] += unidades

    # Todo producto con stock, y los desactivados que sigan en una bodega.
    filas = []
    for producto in sorted(productos.values(), key=lambda p: (p.nombre.lower(), p.id)):
        lugares = en_bodegas.get(producto.id, {})
        if lugares or (producto.activo and producto.stock):
            filas.append(
                {
                    "nombre": producto.nombre,
                    "total": producto.stock,
                    "sala": producto.stock - sum(lugares.values()),
                    "lugares": lugares,
                }
            )

    return templates.TemplateResponse(
        request=request,
        name="bodegas/index.html",
        context={
            "usuario": usuario_actual,
            "bodegas": [
                {"datos": bodega, "unidades": totales[bodega.id]} for bodega in bodegas
            ],
            "activas": [bodega for bodega in bodegas if bodega.estado == "activo"],
            "productos": [p for p in activos if p.stock],
            "filas": filas,
            "movimientos": [
                {
                    "fecha": m.created_at.astimezone(ZONA).strftime("%d/%m/%Y %H:%M"),
                    "producto": productos[m.producto_id].nombre,
                    "bodega": nombres[m.bodega_id],
                    "tipo": m.tipo_movimiento,
                    "cantidad": m.cantidad,
                    "descripcion": m.descripcion or "",
                }
                for m in movimientos
            ],
            "resumen": {
                "bodegas": sum(bodega.estado == "activo" for bodega in bodegas),
                "en_bodega": sum(totales.values()),
                "en_sala": sum(fila["sala"] for fila in filas),
            },
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )


@router.post("/guardar")
def guardar_bodega(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    nombre: str = Form(""),
    ubicacion: str = Form(""),
    descripcion: str = Form(""),
    bodega_id: str = Form(""),
):
    try:
        bodega = BodegaService.guardar(
            db, nombre, ubicacion, descripcion, int(bodega_id) if bodega_id else None
        )
    except ValueError as error:
        db.rollback()
        return volver("/bodegas", error=str(error))
    return volver("/bodegas", mensaje=f"{bodega.nombre} quedó guardada.")


@router.post("/{bodega_id}/estado")
def cambiar_estado(
    db: DatabaseSession,
    usuario_actual: SoloAdministrador,
    bodega_id: int,
    activa: bool = Form(...),
):
    try:
        bodega = BodegaService.cambiar_estado(db, bodega_id, activa)
    except ValueError as error:
        db.rollback()
        return volver("/bodegas", error=str(error))
    return volver(
        "/bodegas", mensaje=f"{bodega.nombre} quedó {'activa' if activa else 'desactivada'}."
    )


@router.post("/mover")
def mover(
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
    producto_id: int = Form(...),
    cantidad: int = Form(...),
    desde: str = Form(""),  # vacío: sala de ventas
    hacia: str = Form(""),
    nota: str = Form("", max_length=200),
):
    try:
        mensaje = BodegaService.mover(
            db,
            producto_id=producto_id,
            cantidad=cantidad,
            desde_id=int(desde) if desde else None,
            hacia_id=int(hacia) if hacia else None,
            usuario_id=usuario_actual.id,
            nota=nota,
        )
    except ValueError as error:
        db.rollback()
        return volver("/bodegas", error=str(error))
    return volver("/bodegas", mensaje=mensaje)
