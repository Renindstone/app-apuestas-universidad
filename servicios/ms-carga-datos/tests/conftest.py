"""Pruebas contra un PostgreSQL de verdad (los candados dependen de él) y sin internet:
docker run -d --name pruebas-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=pruebas postgres:19"""

import os
import tempfile

os.environ |= {
    "DATABASE_URL": os.environ.get("DATABASE_URL_PRUEBAS", "postgresql+psycopg://postgres:pruebas@127.0.0.1:55432/postgres"),
    "CLAVE_INTERNA": "interna", "EUREKA_URL": "", "BSD_CLAVE": "clave-secreta", "CARPETA": tempfile.mkdtemp(),
}

import httpx
import pytest
from app import cliente, fechas, main, modelos, servicios
from app.config import ajustes
from app.errores import ErrorApi
from fastapi.testclient import TestClient

ADMIN = {"X-Usuario-Id": "1", "X-Usuario-Rol": "ADMIN"}
ANA = {"X-Usuario-Id": "2", "X-Usuario-Rol": "APOSTADOR"}


@pytest.fixture(autouse=True)
def tablas_vacias():
    modelos.Base.metadata.drop_all(modelos.motor)
    modelos.Base.metadata.create_all(modelos.motor)


@pytest.fixture(autouse=True)
def red(monkeypatch, tmp_path):
    """Internet de mentira: `red.contesta(petición)` y lo pedido en `red.pedidas`. Sin preparar nada, todo es 404."""
    class Red:
        pedidas: list[httpx.Request] = []
        contesta = staticmethod(lambda _r: httpx.Response(404))

    Red.pedidas = []

    def responder(r):
        Red.pedidas.append(r)
        return Red.contesta(r)

    monkeypatch.setattr(cliente, "red", httpx.Client(transport=httpx.MockTransport(responder)))
    monkeypatch.setattr(cliente.time, "sleep", lambda _s: None)
    monkeypatch.setattr(cliente, "_caida_hasta", {})
    monkeypatch.setattr(ajustes, "carpeta", tmp_path)
    return Red


@pytest.fixture
def api():
    return TestClient(main.app, raise_server_exceptions=False, headers={"X-Clave-Interna": "interna"})


@pytest.fixture
def reloj(monkeypatch):
    from datetime import UTC, datetime

    class Reloj:
        hora = datetime(2026, 12, 16, 15, tzinfo=UTC)  # las 10:00 en Lima

    monkeypatch.setattr(fechas, "ahora", lambda: Reloj.hora)
    return Reloj


class Nucleo:
    """El núcleo de mentira. `rechaza`: ids o tipos de lote que responde con 400. `corta`: guarda y no llega a contestar."""

    def __init__(self):
        self.caido, self.recibidos, self.rechaza, self.corta, self.pedidas = False, [], set(), 0, []
        self.pendientes = {"seasons": {"fdco": [2026], "bsd": [2026]}, "upcoming": [], "played": [], "lineups": []}

    def llamar(self, servicio, metodo, ruta, *, idioma=None, **datos):
        self.pedidas.append((metodo, ruta, datos.get("params")))
        if self.caido:
            raise ErrorApi(503, "SERVICIO_NO_DISPONIBLE", f"{servicio} no está disponible ahora.")
        if ruta == "/interno/carga/pendientes":
            return self.pendientes
        if ruta == "/interno/carga/entrenamiento":
            return {"model_as_of": "2026-12-16", "merged_teams": 0, "archived": 0}
        lote = datos["json"]
        if lote["tipo"] in self.rechaza:
            raise ErrorApi(400, "DATO_INVALIDO", "Lote no válido")
        repetido = lote["id"] in {x["id"] for x in self.recibidos}
        if not repetido:
            self.recibidos.append(lote)
        if self.corta:
            self.corta -= 1
            raise ErrorApi(503, "SERVICIO_NO_DISPONIBLE", "NUCLEO no terminó de responder.")
        return {"rows": 1, "repeated": repetido}


@pytest.fixture
def nucleo(monkeypatch):
    n = Nucleo()
    monkeypatch.setattr(servicios, "llamar", n.llamar)
    return n
