from fastapi import APIRouter
from sqlalchemy import text

from app.core.dependencies import DatabaseSession


router = APIRouter(
    prefix="/health",
    tags=["Estado"],
)


@router.get("")
def health_check() -> dict[str, str]:
    """
    Comprueba que la aplicación FastAPI responde.
    """

    return {
        "status": "ok",
        "application": "Mabri POS",
    }


@router.get("/database")
def database_health_check(
    db: DatabaseSession,
) -> dict[str, str]:
    """
    Comprueba que la aplicación puede consultar PostgreSQL.
    """

    db.execute(text("SELECT 1"))

    return {
        "status": "ok",
        "database": "connected",
    }