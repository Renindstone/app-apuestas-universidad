"""Pruebas contra un PostgreSQL de verdad (los únicos sin distinguir mayúsculas y la concurrencia dependen de él):
docker run -d --name pruebas-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=pruebas postgres:19"""

import os

os.environ |= {
    "DATABASE_URL": os.environ.get("DATABASE_URL_PRUEBAS", "postgresql+psycopg://postgres:pruebas@127.0.0.1:55432/postgres"),
    "JWT_SECRET": "secreto-de-pruebas-con-mas-de-32-caracteres", "CLAVE_INTERNA": "interna", "ADMIN_CLAVE": "clave-del-admin",
    "EUREKA_URL": "",
}

from datetime import UTC, datetime, timedelta

import pytest
from app import main, modelos, usuarios
from fastapi.testclient import TestClient

SECRETO = os.environ["JWT_SECRET"]
ANA = {"nombre_usuario": "ana", "correo": "ana@correo.pe", "clave": "clave-de-ana", "clave_repetida": "clave-de-ana"}


@pytest.fixture(autouse=True)
def tabla_vacia():
    modelos.Base.metadata.drop_all(modelos.motor)
    modelos.Base.metadata.create_all(modelos.motor)


@pytest.fixture
def api_sin_clave():
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture
def api():
    return TestClient(main.app, raise_server_exceptions=False, headers={"X-Clave-Interna": "interna"})


@pytest.fixture
def reloj(monkeypatch):
    class Reloj:
        hora = datetime(2026, 12, 16, 12, tzinfo=UTC)

        def avanza(self, **k):
            self.hora += timedelta(**k)

    r = Reloj()
    monkeypatch.setattr(usuarios, "ahora", lambda: r.hora)
    return r


def registrar(api, **cambio) -> dict:
    r = api.post("/auth/registro", json=ANA | cambio)
    assert r.status_code == 201, r.text
    return r.json()


def entrar(api, nombre="ana", clave="clave-de-ana"):
    return api.post("/auth/login", json={"nombre_usuario": nombre, "clave": clave})


def como(usuario_id, rol="APOSTADOR") -> dict:
    return {"X-Usuario-Id": str(usuario_id), "X-Usuario-Rol": rol}
