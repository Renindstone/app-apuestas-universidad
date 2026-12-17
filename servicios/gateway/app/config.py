"""Ajustes del gateway. Salen de variables de entorno; si falta una obligatoria, no arranca y dice cuál."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)  # el error de arranque no enseña las claves

    jwt_secret: str = Field(min_length=32)  # la misma con la que firma ms-usuarios
    clave_interna: str = Field(min_length=1)
    panel_url: str  # la única web que puede llamar desde un navegador
    eureka_url: str = ""  # vacía: no se consulta (pruebas)


ajustes = Ajustes()
