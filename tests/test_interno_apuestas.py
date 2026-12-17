"""Lo que el núcleo ofrece a ms-apuestas (api/interno_apuestas.py)."""

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.pool import StaticPool

from apuestas.api import app as api
from apuestas.api import interno_apuestas
from apuestas.config import get_settings
from apuestas.db import models as m
from apuestas.services import picks
from apuestas.services.analysis import BetEval

SABADO = datetime(2026, 12, 19, 20, tzinfo=UTC)  # las 15:00 en Lima


@pytest.fixture
def s(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    m.Base.metadata.create_all(engine)

    def con_zona(mt, _ctx):  # PostgreSQL sí devuelve la zona
        set_committed_value(mt, "kickoff_utc", mt.kickoff_utc.replace(tzinfo=UTC))

    with Session(engine) as session:

        @contextmanager
        def scope():
            yield session
            session.flush()

        for modulo in (picks, interno_apuestas):
            monkeypatch.setattr(modulo, "session_scope", scope)
        event.listen(m.Match, "load", con_zona)
        yield session
        event.remove(m.Match, "load", con_zona)


@pytest.fixture
def interno(monkeypatch, s):
    monkeypatch.setattr(get_settings(), "clave_interna", "secreta")
    return TestClient(api.app, headers={"X-Clave-Interna": "secreta"})


def partido(s, local="Arsenal", visitante="Chelsea", inicio=SABADO, **datos) -> m.Match:
    comp = s.scalar(select(m.Competition)) or m.Competition(code="EPL", name="Premier League", country="England", tier="full")
    s.add(comp)
    s.flush()
    season = s.scalar(select(m.Season)) or m.Season(competition_id=comp.id, start_year=2026, label="2026/2027")
    equipos = [m.Team(name=local), m.Team(name=visitante)]
    s.add_all([season, *equipos])
    s.flush()
    mt = m.Match(competition_id=comp.id, season_id=season.id, kickoff_utc=inicio, home_team_id=equipos[0].id,
                 away_team_id=equipos[1].id, **{"status": "scheduled"} | datos)
    s.add(mt)
    s.flush()
    return mt


def apuesta(**cambio) -> BetEval:
    return BetEval(**dict(market="ou_goals", selection="over", line=2.5, bookmaker="bet365", odds=2.0, model_prob=0.6,
                          sharp_prob=None, prob=0.6, fair_odds=1.67, ev=0.2, stake_pct=0.01, confidence=0.7) | cambio)


def analisis(mt, *bets):
    return SimpleNamespace(match=mt, stage="pre_lineup", bets=list(bets), rivalry=None,
                           difficulty={"home": {"ajustada": "media"}, "away": {"ajustada": "alta"}},
                           model=SimpleNamespace(summary=lambda: {"1x2": {"home": 0.5, "draw": 0.3, "away": 0.2}}),
                           min_odds_props=[{"market": "player_goal", "player": "Saka"}])


@pytest.fixture
def modelo(monkeypatch):
    """`modelo.bets[id del partido]`: lo que da el análisis. Una excepción la lanza."""
    m_ = SimpleNamespace(bets={}, previas=[])

    def analyze(_s, _bundle, mt):
        bets = m_.bets.get(mt.id, [])
        if isinstance(bets, Exception):
            raise bets
        return analisis(mt, *bets)

    monkeypatch.setattr(picks, "analyze", analyze)
    monkeypatch.setattr(picks, "load_bundle", lambda: "modelo")
    monkeypatch.setattr(picks.predictions, "store", lambda _s, an, *_: m_.previas.append(an.match.id))
    monkeypatch.setattr(picks.radar, "flagged_now", lambda: {})
    monkeypatch.setattr(picks.radar, "alerts_for_match", lambda *_: [{"team": "Arsenal"}])
    return m_


# --------------------------------------------------------------------------- candidatas


def test_candidatas_trae_solo_las_de_valor_positivo(s, interno, modelo):
    mt = partido(s)
    modelo.bets[mt.id] = [apuesta(), apuesta(selection="under", ev=-0.05), apuesta(market="ou_corners", line=9.5, eligible=False)]
    r = interno.get("/interno/candidatas?dia=2026-12-19").json()
    assert (r["date"], r["has_odds"], len(r["matches"])) == ("2026-12-19", True, 1)
    assert [(b["market"], b["eligible"], b["goal_market"]) for b in r["bets"]] == [("ou_goals", True, True), ("ou_corners", False, False)]
    assert r["bets"][0]["match_id"] == mt.id and r["bets"][0]["label"] and r["bets"][0]["ev"] == 0.2
    fila = r["matches"][0]
    assert (fila["home"], fila["away"], fila["competition"], fila["competition_name"]) == ("Arsenal", "Chelsea", "EPL", "Premier League")
    assert datetime.fromisoformat(fila["kickoff_utc"]) == SABADO and fila["kickoff_local"] == "15:00"
    assert fila["alerts"] == [{"team": "Arsenal"}] and fila["1x2"]["home"] == 0.5
    assert r["props_to_check"][0]["match"] == "Arsenal vs Chelsea"


def test_guarda_la_previa_de_cada_partido(s, interno, modelo):
    ids = [partido(s).id, partido(s, "Everton", "Fulham").id]
    interno.get("/interno/candidatas?dia=2026-12-19")
    assert modelo.previas == ids


def test_un_partido_que_falla_no_tumba_el_dia(s, interno, modelo):
    malo, bueno = partido(s), partido(s, "Everton", "Fulham")
    modelo.bets = {malo.id: RuntimeError("raro"), bueno.id: [apuesta()]}
    r = interno.get("/interno/candidatas?dia=2026-12-19").json()
    assert [x["match_id"] for x in r["matches"]] == [bueno.id] and len(r["bets"]) == 1


def test_sin_cuotas_de_ninguna_casa_lo_dice(s, interno, modelo):
    partido(s)
    assert interno.get("/interno/candidatas?dia=2026-12-19").json()["has_odds"] is False


def test_dia_mal_escrito_responde_400(interno):
    for dia in ("mañana", "2026-13-40", ""):
        r = interno.get("/interno/candidatas", params={"dia": dia})
        assert (r.status_code, r.json()["error"]) == (400, "DATO_INVALIDO")


def test_sin_modelo_responde_503(s, interno, monkeypatch):
    monkeypatch.setattr(picks, "load_bundle", lambda: (_ for _ in ()).throw(FileNotFoundError()))
    assert interno.get("/interno/candidatas?dia=2026-12-19").status_code == 503


def test_lo_interno_pide_la_clave_pero_no_un_usuario(s, modelo, monkeypatch):
    monkeypatch.setattr(get_settings(), "clave_interna", "secreta")
    assert TestClient(api.app).get("/interno/candidatas?dia=2026-12-19").status_code == 403
