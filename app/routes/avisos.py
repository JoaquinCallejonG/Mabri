from fastapi import APIRouter

from app.core.dependencies import DatabaseSession, UsuarioActual
from app.services.avisos_service import AvisosService
from app.services.usuario_service import ADMINISTRADOR


router = APIRouter(prefix="/avisos", tags=["avisos"])


@router.get("")
def listar_avisos(db: DatabaseSession, usuario_actual: UsuarioActual):
    """Alimenta la campana que aparece en todas las pantallas."""
    return {"avisos": AvisosService.listar(db, usuario_actual.rol == ADMINISTRADOR)}
