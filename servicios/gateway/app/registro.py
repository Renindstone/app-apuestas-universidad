"""Dónde está cada servicio, según Eureka."""

import asyncio
import logging
from collections import defaultdict

import httpx

from app.rutas import TABLA

log = logging.getLogger("uvicorn.error")
CADA_S = 5


class Registro:
    def __init__(self) -> None:
        self._vivas: dict[str, list[str]] = {}
        self._ultimas: dict[str, list[str]] = {}
        self._turno: dict[str, int] = defaultdict(int)

    def guardar(self, vivas: dict[str, list[str]]) -> None:
        """Lo que dice Eureka ahora. Las últimas direcciones conocidas no se olvidan: si Eureka se cae o acaba de
        reiniciarse, los servicios siguen donde estaban."""
        self._vivas = vivas
        self._ultimas |= vivas

    def direccion(self, servicio: str) -> str | None:
        """Una copia del servicio, por turnos."""
        copias = self._ultimas.get(servicio)
        if not copias:
            return None
        self._turno[servicio] += 1
        return copias[self._turno[servicio] % len(copias)]

    def conocidas(self, servicio: str) -> int:
        return len(self._ultimas.get(servicio, []))

    def copias(self) -> dict[str, int]:
        return {s: len(self._vivas.get(s, [])) for s in sorted({fila[2] for fila in TABLA})}

    @staticmethod
    def leer(datos: dict) -> dict[str, list[str]]:
        vivas = {}
        for app in datos["applications"]["application"]:
            copias = [f"http://{i['hostName']}:{i['port']['$']}" for i in app["instance"] if i["status"] == "UP"]
            if copias:
                vivas[app["name"]] = sorted(copias)
        return vivas

    async def seguir(self, url: str, cliente: httpx.AsyncClient) -> None:
        """Pregunta a Eureka cada 5 segundos, sin parar."""
        while True:
            try:
                r = await cliente.get(f"{url}/apps", headers={"Accept": "application/json"}, timeout=3)
                self.guardar(self.leer(r.raise_for_status().json()))
            except (httpx.HTTPError, ValueError, KeyError) as e:
                log.warning("Eureka no responde (%s): se usan las últimas direcciones", type(e).__name__)
                self._vivas = {}
            await asyncio.sleep(CADA_S)
