"""Configuración centralizada de la aplicación desde variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    name: str
    user: str
    password: str
    timezone: str

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.name and self.user)


@dataclass(frozen=True)
class AppConfig:
    data_source: str  # "auto", "postgres", "csv"
    data_dir: Path
    assets_dir: Path
    db: DatabaseConfig
    host: str
    port: int
    debug: bool


def load_config() -> AppConfig:
    """Carga la configuración desde variables de entorno con valores seguros por defecto."""
    db_config = DatabaseConfig(
        host=os.getenv("DB_HOST", "").strip(),
        port=int(os.getenv("DB_PORT", "5432")),
        name=os.getenv("DB_NAME", "thingsboard").strip(),
        user=os.getenv("DB_USER", "postgres").strip(),
        password=os.getenv("DB_PASSWORD", ""),
        timezone=os.getenv("DB_TIMEZONE", "UTC+3").strip(),
    )

    data_source = os.getenv("DATA_SOURCE", "auto").strip().lower()
    if data_source not in {"auto", "postgres", "csv"}:
        data_source = "auto"

    return AppConfig(
        data_source=data_source,
        data_dir=BASE_DIR / "data",
        assets_dir=BASE_DIR / "assets",
        db=db_config,
        host=os.getenv("APP_HOST", "127.0.0.1").strip(),
        port=int(os.getenv("APP_PORT", "8050")),
        debug=os.getenv("APP_DEBUG", "false").strip().lower() in {"1", "true", "yes"},
    )
