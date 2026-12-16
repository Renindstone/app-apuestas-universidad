"""Registro en Eureka, para que el gateway y los demás servicios encuentren a este por su nombre."""

import asyncio
import contextlib
import logging
import socket

from py_eureka_client import eureka_client

log = logging.getLogger("uvicorn.error")
REINTENTO_S = 5


async def _registrar(url: str, nombre: str, puerto: int) -> None:
    while True:
        try:
            await eureka_client.init_async(
                eureka_server=url, app_name=nombre, instance_port=puerto,
                instance_host=socket.gethostbyname(socket.gethostname()),
                renewal_interval_in_secs=5, duration_in_secs=10)
            return
        except Exception as e:  # noqa: BLE001 - sin Eureka el servicio funciona igual; se vuelve a intentar
            log.warning("Eureka no responde (%s); se reintenta en %d s", e, REINTENTO_S)
            await asyncio.sleep(REINTENTO_S)


@contextlib.asynccontextmanager
async def registrado(url: str, nombre: str, puerto: int):
    tarea = asyncio.create_task(_registrar(url, nombre, puerto)) if url else None
    try:
        yield
    finally:
        if tarea:
            tarea.cancel()
            with contextlib.suppress(Exception):
                await eureka_client.stop_async()
