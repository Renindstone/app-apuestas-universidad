"""Ajustes del gateway. Salen de variables de entorno; si falta una obligatoria, no arranca y dice cuál."""

from pydantic import Field
from pydantic_settings import BaseSettings


class Ajustes(BaseSettings):
    jwt_secret: str = Field(min_length=32)  # la misma con la que firma ms-usuarios
    clave_interna: str = Field(min_length=1)
    panel_url: str  # la única web que puede llamar desde un navegador
    eureka_url: str = ""  # vacía: no se consulta (pruebas)


ajustes = Ajustes()
