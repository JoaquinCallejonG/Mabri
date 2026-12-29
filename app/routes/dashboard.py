from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.core.fechas import ahora
from app.repositories.usuario_repository import UsuarioRepository
from app.services.avisos_service import AvisosService
from app.services.dashboard_service import DashboardService
from app.services.usuario_service import ADMINISTRADOR
from app.templates_config import templates


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def obtener_saludo(hora: int) -> str:
    if hora < 12:
        return "Buenos días"
    if hora < 20:
        return "Buenas tardes"
    return "Buenas noches"


def _construir_caja(db, resumen: dict | None) -> dict | None:
    if resumen is None:
        return None

    sesion = resumen["sesion"]
    abrio = UsuarioRepository.buscar_por_id(db, sesion.usuario_apertura_id)

    return {
        "estado": sesion.estado,
        "turno": sesion.turno,
        "fecha_apertura": sesion.fecha_apertura.strftime("%d/%m/%Y"),
        "hora_apertura": sesion.fecha_apertura.strftime("%H:%M"),
        "usuario_nombre": abrio.nombre,
        "cantidad_ventas": resumen["cantidad_ventas"],
        "total_ventas": resumen["total_ventas"],
        "efectivo_esperado": resumen["efectivo_esperado"],
    }


@router.get("", response_class=HTMLResponse, name="ver_dashboard")
def ver_dashboard(
    request: Request,
    db: DatabaseSession,
    usuario_actual: UsuarioActual,
):
    momento = ahora()
    resumen_dia = DashboardService.resumir_dia(db, momento.date())

    return templates.TemplateResponse(
        request=request,
        name="dashboard/index.html",
        context={
            "usuario": usuario_actual,
            "fecha_actual": momento.strftime("%d/%m/%Y"),
            "saludo": obtener_saludo(momento.hour),
            "caja": _construir_caja(db, DashboardService.resumir_caja(db)),
            "resumen_dia": resumen_dia,
            "stock": DashboardService.resumir_stock(db),
            "ventas_recientes": DashboardService.ultimas_ventas(db, momento.date()),
            "avisos": AvisosService.listar(db, usuario_actual.rol == ADMINISTRADOR),
            "mensaje": request.query_params.get("mensaje"),
            "error": request.query_params.get("error"),
        },
    )
