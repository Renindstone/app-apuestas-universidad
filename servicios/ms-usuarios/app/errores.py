"""Todos los errores salen igual que en los demás servicios: {"error": "CODIGO", "detalle": "...", "campo": "..."}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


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
    propio = (primero.get("ctx") or {}).get("error")  # el mensaje de nuestras validaciones
    detalle = str(propio) if isinstance(propio, ValueError) else "Falta este dato o no es válido."
    return respuesta(400, "DATO_INVALIDO", detalle, str(primero["loc"][-1]))


def instalar(app: FastAPI) -> None:
    app.add_exception_handler(ErrorApi, _error_api)
    app.add_exception_handler(RequestValidationError, _dato_invalido)
