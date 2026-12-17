"""Cómo encuentra y llama este servicio a los demás: pregunta a Eureka dónde están, sin pasar por el gateway."""

import asyncio
import itertools
import logging
from typing import Any

import httpx

from app.config import ajustes
from app.errores import ErrorApi

log = logging.getLogger("uvicorn.error")
CADA_S = 5
NUCLEO, USUARIOS = "NUCLEO", "MS-USUARIOS"


class Directorio:
    """Las últimas direcciones conocidas no se olvidan: si Eureka se cae, los servicios siguen donde estaban."""

    def __init__(self) -> None:
        self._direcciones: dict[str, list[str]] = {}
        self._turno = itertools.count()

    def guardar(self, vivas: dict[str, list[str]]) -> None:
        self._direcciones = self._direcciones | vivas

    def direccion(self, servicio: str) -> str | None:
        """Una copia del servicio, por turnos."""
        copias = self._direcciones.get(servicio)
        return copias[next(self._turno) % len(copias)] if copias else None

    @staticmethod
    def leer(datos: dict) -> dict[str, list[str]]:
        vivas = {}
        for app in datos["applications"]["application"]:
            copias = [f"http://{i['hostName']}:{i['port']['$']}" for i in app["instance"] if i["status"] == "UP"]
            if copias:
                vivas[app["name"]] = sorted(copias)
        return vivas


directorio = Directorio()
# Menos que los 30 segundos que espera el gateway: así quien usa el panel recibe el motivo
cliente = httpx.Client(timeout=httpx.Timeout(25, connect=2))


def _preguntar(url: str) -> None:
    try:
        r = cliente.get(f"{url}/apps", headers={"Accept": "application/json"}, timeout=3)
        directorio.guardar(Directorio.leer(r.raise_for_status().json()))
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("Eureka no responde (%s): se usan las últimas direcciones", type(e).__name__)


async def seguir(url: str) -> None:
    """Pregunta a Eureka cada 5 segundos, sin parar."""
    while True:
        await asyncio.to_thread(_preguntar, url)
        await asyncio.sleep(CADA_S)


def llamar(servicio: str, metodo: str, ruta: str, *, idioma: str | None = None, **datos) -> Any:
    """Lo que contesta otro servicio. Sus errores de datos (400, 404) y su «no disponible» (503) llegan tal cual."""
    cabeceras = {"X-Clave-Interna": ajustes.clave_interna} | ({"Accept-Language": idioma} if idioma else {})
    for _ in range(2):  # si una copia no conecta, se prueba con otra: la petición no llegó a hacerse
        base = directorio.direccion(servicio)
        if base is None:
            break
        try:
            r = cliente.request(metodo, base + ruta, headers=cabeceras, **datos)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            continue
        except httpx.HTTPError as e:
            raise _caido(servicio) from e
        if r.is_success:
            return r.json()
        try:
            cuerpo = r.json()
            if r.status_code in (400, 404, 503):
                raise ErrorApi(r.status_code, cuerpo["error"], cuerpo["detalle"])
        except (ValueError, KeyError, TypeError):
            pass
        log.error("%s respondió %s a %s %s", servicio, r.status_code, metodo, ruta)
        break
    raise _caido(servicio)


def _caido(servicio: str) -> ErrorApi:
    return ErrorApi(503, "SERVICIO_NO_DISPONIBLE", f"{servicio} no está disponible ahora. Vuelve a probar en un momento.")
