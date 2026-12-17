"""Ajustes del servicio. Salen de variables de entorno; si falta una obligatoria, el servicio no arranca y dice cuál."""

from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LIMA = ZoneInfo("America/Lima")


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)  # el error de arranque no enseña las claves

    database_url: str
    clave_interna: str = Field(min_length=1)
    eureka_url: str = ""  # vacía: no se registra (pruebas)

    # El corte: lo que tiene que cumplir una cuota para ser apuesta del día. Los nombres son los que lee el núcleo, que
    # también lo necesita en «Evaluar cuota»: se escribe una sola vez, en infra/docker-compose.yml
    cuota_min: float = Field(1.50, validation_alias="APUESTAS_PICK_MIN_ODDS")
    cuota_max: float = Field(2.60, validation_alias="APUESTAS_PICK_MAX_ODDS")
    prob_min: float = Field(0.60, validation_alias="APUESTAS_PICK_MIN_PROB")
    valor_min: float = Field(0.03, validation_alias="APUESTAS_PICK_MIN_EV")
    confianza_min: float = Field(0.50, validation_alias="APUESTAS_PICK_MIN_CONFIDENCE")
    lista_cuota_min: float = Field(1.20, validation_alias="APUESTAS_VALUE_LIST_MIN_ODDS")

    # Pérdidas, en parte de la banca, desde las que se avisa
    limite_dia: float = 0.05
    limite_semana: float = 0.10


ajustes = Ajustes()
