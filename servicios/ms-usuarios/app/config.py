"""Ajustes del servicio. Salen de variables de entorno; si falta una obligatoria, el servicio no arranca y dice cuál."""

from pydantic import Field
from pydantic_settings import BaseSettings


class Ajustes(BaseSettings):
    database_url: str
    jwt_secret: str = Field(min_length=32)  # la misma que usa el gateway
    clave_interna: str = Field(min_length=1)
    admin_clave: str = ""
    eureka_url: str = ""  # vacía: no se registra (pruebas)


ajustes = Ajustes()
