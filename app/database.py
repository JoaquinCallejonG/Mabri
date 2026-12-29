from collections.abc import Generator

from datetime import datetime

from sqlalchemy import DateTime, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


settings = get_settings()


class Base(DeclarativeBase):
    """
    Clase base de la que heredarán todos los modelos SQLAlchemy.
    """

    # Toda fecha con hora se guarda con zona horaria.
    type_annotation_map = {datetime: DateTime(timezone=True)}


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=settings.app_debug,
    # Las horas se leen en hora de Chile, esté donde esté el servidor.
    connect_args={"options": "-c timezone=America/Santiago"},
)


SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """
    Abre una sesión para una solicitud y garantiza su cierre posterior.
    """

    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()