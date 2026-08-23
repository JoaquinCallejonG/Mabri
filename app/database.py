from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


settings = get_settings()


class Base(DeclarativeBase):
    """
    Clase base de la que heredarán todos los modelos SQLAlchemy.
    """

    pass


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=settings.app_debug,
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