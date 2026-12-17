"""«Por qué falló»: la previa guardada frente a lo que pasó cuando se pierde la apuesta del día."""

from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from test_weekly import KICKOFF, add_played, build_week, make_teams, no_bundle

from apuestas.db import models as m
from apuestas.services import failure

ELEGIDA = KICKOFF - timedelta(hours=6)  # cuándo se propuso la apuesta


@pytest.fixture
def s(monkeypatch):
    no_bundle(monkeypatch)
    engine = create_engine("sqlite://")
    m.Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_fallo_con_previa(s):
    played, arsenal = build_week(s)
    r = failure.match_report(s, played, ELEGIDA)
    assert r["has_preview"] is True and r["score"] == "2-1"
    home = next(t for t in r["teams"] if t["side"] == "home")
    assert home["team"] == "Arsenal" and any(i["item"] == "goals" for i in home["items"])
    assert 0 < len(r["players"]) <= 3 and r["players"][0]["name"] == "Saka"


def test_fallo_sin_previa(s):
    a, b = make_teams(s, 2)
    mt = add_played(s, a, b, KICKOFF, 2, 0)
    r = failure.match_report(s, mt, ELEGIDA)
    assert r["has_preview"] is False and r["teams"] == [] and r["players"] == []


def test_lo_avisaba(s):
    a, b, c = make_teams(s, 3)
    add_played(s, a, c, KICKOFF - timedelta(days=7), 1, 0, p_home=5.0, p_draw=4.0, p_away=1.6)  # batacazo de a
    mt = add_played(s, a, b, KICKOFF, 1, 1)
    r = failure.match_report(s, mt, ELEGIDA)
    assert [(f["team"], f["kind"]) for f in r["flagged"]] == [(a.name, "racha")]


