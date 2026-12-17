"""Lo que une al núcleo con los microservicios: la clave interna, el usuario que manda el gateway y Eureka."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
import socket
from collections.abc import AsyncIterator

from fastapi import Request
from fastapi.responses import JSONResponse
from py_eureka_client import eureka_client

from apuestas.config import get_settings

log = logging.getLogger(__name__)

PUERTO = 8084
REINTENTO_S = 5


def error(estado: int, codigo: str, detalle: str) -> JSONResponse:
    return JSONResponse({"error": codigo, "detalle": detalle}, estado)


async def solo_gateway(request: Request, call_next):
    """Rechaza lo que no traiga la clave interna. /health queda libre: lo consulta Docker."""
    clave = get_settings().clave_interna
    recibida = request.headers.get("x-clave-interna", "")
    if request.url.path != "/health" and not (clave and hmac.compare_digest(recibida.encode(), clave.encode())):
        return error(403, "NO_INTERNO", "Este servicio solo atiende al gateway.")
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001 - sin esto la conexión se corta y falla también la petición de quien venga detrás
        log.exception("Fallo en %s %s", request.method, request.url.path)
        return error(500, "ERROR_INTERNO", "Algo falló en el servidor. Vuelve a probar en un momento.")


async def _registrar() -> None:
    while True:
        try:
            await eureka_client.init_async(
                eureka_server=get_settings().eureka_url, app_name="NUCLEO", instance_port=PUERTO,
                instance_host=socket.gethostbyname(socket.gethostname()),
                renewal_interval_in_secs=5, duration_in_secs=10)
            return
        except Exception as exc:  # noqa: BLE001 - sin Eureka la API sirve igual; se vuelve a intentar
            log.warning("Eureka no responde (%s); se reintenta en %d s", exc, REINTENTO_S)
            await asyncio.sleep(REINTENTO_S)


@contextlib.asynccontextmanager
async def registrado() -> AsyncIterator[None]:
    """Registrado en Eureka mientras la API está en marcha."""
    tarea = asyncio.create_task(_registrar()) if get_settings().eureka_url else None
    try:
        yield
    finally:
        if tarea is not None:
            tarea.cancel()
            with contextlib.suppress(Exception):
                await eureka_client.stop_async()
