"""Todos los errores salen igual que en los demás servicios: {"error": "CODIGO", "detalle": "...", "campo": "..."}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# Mensaje de los campos cuya validación hace Pydantic
CAMPOS = {"odds": "La cuota tiene que ser un número mayor que 1.", "total_odds": "La cuota total tiene que ser un número mayor que 1.",
          "stake": "El importe tiene que ser un número mayor que 0.", "dia": "Escribe el día como 2026-12-31.",
          "notes": "Las notas tienen 1000 letras como mucho."}


class ErrorApi(Exception):
    def __init__(self, estado: int, codigo: str, detalle: str, campo: str | None = None):
        super().__init__(detalle)
        self.estado, self.codigo, self.detalle, self.campo = estado, codigo, detalle, campo


def respuesta(estado: int, codigo: str, detalle: str, campo: str | None = None) -> JSONResponse:
    return JSONResponse({"error": codigo, "detalle": detalle} | ({"campo": campo} if campo else {}), estado)


async def _error_api(_: Request, e: ErrorApi) -> JSONResponse:
    return respuesta(e.estado, e.codigo, e.detalle, e.campo)


async def _dato_invalido(_: Request, e: RequestValidationError) -> JSONResponse:
    primero = e.errors()[0]
    campo = str(primero["loc"][-1])
    return respuesta(400, "DATO_INVALIDO", CAMPOS.get(campo, "Falta este dato o no es válido."), campo)


def instalar(app: FastAPI) -> None:
    app.add_exception_handler(ErrorApi, _error_api)
    app.add_exception_handler(RequestValidationError, _dato_invalido)
