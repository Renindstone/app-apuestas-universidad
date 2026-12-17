"""Ajustes del servicio. Salen de variables de entorno; si falta una obligatoria, el servicio no arranca y dice cuál."""

from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings

LIMA = ZoneInfo("America/Lima")


class Ajustes(BaseSettings):
    database_url: str
    clave_interna: str = Field(min_length=1)
    eureka_url: str = ""  # vacía: no se registra ni programa tareas (pruebas)
    bsd_clave: str = ""  # gratuita, de sports.bzzoiro.com. Vacía: solo football-data
    # BSD deja 7.500 al día por clave. El tope es menor porque la del dueño la usa también el programa principal
    bsd_max_dia: int = Field(1200, ge=0)
    carpeta: Path = Path("var")  # la caché de las descargas


ajustes = Ajustes()
