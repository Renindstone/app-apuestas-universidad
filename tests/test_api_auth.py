"""El núcleo solo atiende al gateway: exige la clave interna y toma el usuario de su cabecera."""

import pytest
from fastapi.testclient import TestClient

from apuestas.api import app as api
from apuestas.config import Settings, get_settings
from apuestas.services import tracker


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(get_settings(), "clave_interna", "secreta")
    monkeypatch.setattr(api.queries, "me", lambda user: {"username": user})
    monkeypatch.setattr(api.queries, "team_logo", lambda _id: (_ for _ in ()).throw(FileNotFoundError()))
    return TestClient(api.app)  # sin «with»: no arranca el registro en Eureka


INTERNA = {"X-Clave-Interna": "secreta"}


def test_sin_clave_interna_no_entra_ni_desde_la_propia_maquina(cliente):
    for cabeceras in ({}, {"X-Usuario-Id": "7"}, {"X-Clave-Interna": "otra", "X-Usuario-Id": "7"}):
        r = cliente.get("/matches", headers=cabeceras)
        assert (r.status_code, r.json()["error"]) == (403, "NO_INTERNO")


def test_si_la_clave_no_esta_configurada_no_entra_nadie(cliente, monkeypatch):
    monkeypatch.setattr(get_settings(), "clave_interna", "")
    assert cliente.get("/me", headers={"X-Clave-Interna": "", "X-Usuario-Id": "7"}).status_code == 403


def test_el_usuario_sale_de_la_cabecera(cliente):
    assert cliente.get("/me", headers=INTERNA | {"X-Usuario-Id": "7"}).json()["username"] == "u7"


@pytest.mark.parametrize("cabeceras", [{}, {"X-Usuario-Id": "abc"}, {"X-Usuario-Id": ""}])
def test_con_clave_pero_sin_usuario_responde_401(cliente, cabeceras):
    r = cliente.get("/bets", headers=INTERNA | cabeceras)
    assert (r.status_code, r.json()["error"]) == (401, "NO_AUTORIZADO")


def test_health_y_escudos_no_piden_usuario(cliente):
    assert cliente.get("/health").status_code == 200
    assert cliente.get("/teams/999999/logo", headers=INTERNA).status_code == 404
    assert cliente.get("/teams/999999/logo").status_code == 403


def test_un_dato_mal_puesto_responde_400_con_el_formato_comun(cliente):
    r = cliente.put("/bankroll", json={"bankroll": "mucho"}, headers=INTERNA | {"X-Usuario-Id": "7"})
    assert (r.status_code, r.json()["error"], type(r.json()["detalle"])) == (400, "DATO_INVALIDO", str)


def test_la_ia_esta_apagada_para_todos(monkeypatch):
    assert Settings.model_fields["ia_disponible"].default is False
    monkeypatch.setattr(get_settings(), "ia_disponible", False)
    assert tracker.ai_enabled(None, "u7") is False
