"""Configuración central, leída de variables de entorno (prefijo APUESTAS_) y del archivo .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APUESTAS_", env_file=PROJECT_DIR / ".env", extra="ignore"
    )

    database_url: str = "postgresql+psycopg://apuestas@127.0.0.1:5433/apuestas"
    timezone: str = "America/Lima"
    var_dir: Path = PROJECT_DIR / "var"

    # FotMob puso una comprobación anti-bots en su API (15-12-2026) y no se esquiva (regla 2): apagada, no se le pide
    # nada y el calendario y los resultados salen de football-data
    fotmob_enabled: bool = False
    # Bzzoiro Sports Data (gratis, 7.500 peticiones al día): alineaciones, bajas, jugadores y calendario. Vacía = no se usa
    bsd_key: str = ""

    # Los microservicios (docs/universidad/diseno.md). Sin clave interna la API no atiende a nadie
    clave_interna: str = ""
    eureka_url: str = ""

    # Fuentes opcionales
    oddspapi_key: str = ""
    # Casas de OddsPapi (slugs). Cada una cuesta 1 petición al día. betano.pe = Betano Perú; Pinnacle da la
    # referencia del mercado afilado en Champions. Añade ",bet365" para sus cuotas de Champions (+30 al mes)
    oddspapi_bookmakers: str = "betano.pe,pinnacle"
    # Solo se piden las competiciones con partidos en los próximos N días: la API admite 5 torneos por petición y,
    # si juegan más (con diez competiciones, casi cada día), hace una segunda petición por casa
    oddspapi_window_days: float = 3.0

    # Acceso educado a fuentes externas: segundos mínimos entre peticiones al mismo host
    http_min_interval: float = 1.5
    http_user_agent: str = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"

    # Temporadas de historial que usan los modelos (además de la actual)
    history_seasons: int = 3
    # Entrenar también con las ligas extra de football-data (Austria, Noruega...). Se descargan siempre, pero con
    # el modelo actual no mejoran el backtest de las copas europeas (ver docs/modelos.md)
    extra_leagues_in_model: bool = False

    # Parte de la banca que se sugiere en cada cuota
    kelly_fraction: float = 0.25
    max_stake_pct: float = 0.03

    # El corte de la apuesta del día. Los mismos valores los usa ms-apuestas: se ponen en infra/docker-compose.yml
    pick_min_odds: float = 1.50
    pick_max_odds: float = 2.60
    # Decisión del dueño (5-11-2026): ni en el corte ni en las listas de apuestas con valor sale nada por debajo
    pick_min_prob: float = 0.60
    pick_min_ev: float = 0.03
    # Decisión del dueño (15-12-2026; antes, 0,60): sin alineaciones la confianza no pasa de 0,60 y no salía ninguna.
    # No mejora el resultado: docs/modelos.md, sección 6
    pick_min_confidence: float = 0.50
    # Las cuotas más bajas no salen en la lista «Con valor» de Hoy (a 1.01-1.19 casi no hay margen que ganar)
    value_list_min_odds: float = 1.20

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def cache_dir(self) -> Path:
        return self.var_dir / "cache"

    @property
    def archive_dir(self) -> Path:
        return self.var_dir / "archive"


@lru_cache
def get_settings() -> Settings:
    return Settings()
