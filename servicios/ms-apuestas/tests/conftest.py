"""Pruebas contra un PostgreSQL de verdad (los bloqueos y la concurrencia dependen de él):
docker run -d --name pruebas-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=pruebas postgres:19"""

import os

os.environ |= {
    "DATABASE_URL": os.environ.get("DATABASE_URL_PRUEBAS", "postgresql+psycopg://postgres:pruebas@127.0.0.1:55432/postgres"),
    "CLAVE_INTERNA": "interna", "EUREKA_URL": "",
}

import pytest
from app import main, modelos, servicios
from app.errores import ErrorApi
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def tablas_vacias():
    modelos.Base.metadata.drop_all(modelos.motor)
    modelos.Base.metadata.create_all(modelos.motor)


@pytest.fixture
def api():
    return TestClient(main.app, raise_server_exceptions=False, headers={"X-Clave-Interna": "interna"})


class Falsos:
    """El núcleo y ms-usuarios de mentira: `respuestas[(servicio, ruta)]` es lo que contestan, o una función que lo da."""

    def __init__(self):
        self.respuestas, self.caidos, self.pedidas = {}, set(), []

    def llamar(self, servicio, metodo, ruta, *, idioma=None, **datos):
        self.pedidas.append((servicio, metodo, ruta, idioma, datos))
        if servicio in self.caidos:
            raise ErrorApi(503, "SERVICIO_NO_DISPONIBLE", f"{servicio} no está disponible ahora.")
        r = self.respuestas[servicio, ruta]
        return r(datos) if callable(r) else r


@pytest.fixture
def falsos(monkeypatch):
    f = Falsos()
    monkeypatch.setattr(servicios, "llamar", f.llamar)
    return f


def como(usuario_id) -> dict:
    return {"X-Usuario-Id": str(usuario_id), "X-Usuario-Rol": "APOSTADOR"}


ANA, LUIS = como(1), como(2)
