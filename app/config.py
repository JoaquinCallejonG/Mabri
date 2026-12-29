from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Configuración principal de la aplicación.

    Los valores se obtienen desde variables de entorno o desde el archivo .env.
    """

    app_name: str = Field(default="Mabri POS", alias="APP_NAME")
    app_env: Literal["development", "testing", "production"] = Field(
        default="development",
        alias="APP_ENV",
    )
    app_debug: bool = Field(default=False, alias="APP_DEBUG")
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")

    database_url: str = Field(alias="DATABASE_URL")

    secret_key: str = Field(alias="SECRET_KEY")
    session_cookie_name: str = Field(
        default="mabri_session",
        alias="SESSION_COOKIE_NAME",
    )
    session_max_age: int = Field(
        default=28800,
        alias="SESSION_MAX_AGE",
    )

    # Carpeta privada con los PDF de las facturas. Se respalda junto con la base.
    archivos_dir: str = Field(default="archivos", alias="ARCHIVOS_DIR")

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    """
    Entrega una instancia reutilizable de configuración.

    lru_cache evita leer y validar el archivo .env en cada solicitud.
    """
    return Settings()