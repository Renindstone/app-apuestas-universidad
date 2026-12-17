"""El núcleo solo atiende al gateway y a los otros servicios: exige la clave interna."""

import pytest
from fastapi.testclient import TestClient

from apuestas.api import app as api
from apuestas.config import get_settings

INTERNA = {"X-Clave-Interna": "secreta"}


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(get_settings(), "clave_interna", "secreta")
    monkeypatch.setattr(api.queries, "upcoming", lambda days, competition: [{"days": days}])
    monkeypatch.setattr(api.queries, "team_logo", lambda _id: (_ for _ in ()).throw(FileNotFoundError()))
    return TestClient(api.app)  # sin «with»: no arranca el registro en Eureka


def test_sin_clave_interna_no_entra_ni_desde_la_propia_maquina(cliente):
    for cabeceras in ({}, {"X-Usuario-Id": "7"}, {"X-Clave-Interna": "otra", "X-Usuario-Id": "7"}):
        r = cliente.get("/matches", headers=cabeceras)
        assert (r.status_code, r.json()["error"]) == (403, "NO_INTERNO")


def test_si_la_clave_no_esta_configurada_no_entra_nadie(cliente, monkeypatch):
    monkeypatch.setattr(get_settings(), "clave_interna", "")
    assert cliente.get("/matches", headers={"X-Clave-Interna": ""}).status_code == 403


def test_con_la_clave_entra(cliente):
    assert cliente.get("/matches?days=5", headers=INTERNA).json() == [{"days": 5}]


def test_health_no_pide_la_clave(cliente):
    assert cliente.get("/health").status_code == 200
    assert cliente.get("/teams/999999/logo", headers=INTERNA).status_code == 404
    assert cliente.get("/teams/999999/logo").status_code == 403


def test_un_dato_mal_puesto_responde_400_con_el_formato_comun(cliente):
    r = cliente.get("/matches?days=muchos", headers=INTERNA)
    assert (r.status_code, r.json()["error"], type(r.json()["detalle"])) == (400, "DATO_INVALIDO", str)
