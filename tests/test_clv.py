"""CLV: la cuota tomada frente a la justa (sin margen) de la referencia más afilada que haya antes del partido."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from apuestas.betting import odds as oddsmath
from apuestas.db import models as m
from apuestas.services import picks
from apuestas.services.analysis import book_fair_prob

KICKOFF = datetime(2026, 10, 25, 15, tzinfo=UTC)


@pytest.fixture
def s(monkeypatch):
    engine = create_engine("sqlite://")
    m.Base.metadata.create_all(engine)
    with Session(engine) as session:

        @contextmanager
        def scope():
            yield session

        monkeypatch.setattr(picks, "session_scope", scope)
        yield session


def match(s):
    comp = m.Competition(code="LAL", name="LaLiga", country="Spain", tier="full")
    s.add(comp)
    s.flush()
    season = m.Season(competition_id=comp.id, start_year=2026, label="2026/2027")
    home, away = m.Team(name="Barcelona"), m.Team(name="Real Madrid")
    s.add_all([season, home, away])
    s.flush()
    mt = m.Match(competition_id=comp.id, season_id=season.id, kickoff_utc=KICKOFF, home_team_id=home.id,
                 away_team_id=away.id, status="finished", home_goals=2, away_goals=1)
    s.add(mt)
    s.flush()
    return mt


def odds(s, mt, rows):
    """rows: (casa, tipo, selección, línea, cuota, minutos antes del inicio)."""
    start = s.query(m.OddsSnapshot).count() + 1
    s.add_all([m.OddsSnapshot(id=i, match_id=mt.id, bookmaker=book, market="ou_goals_home", selection=sel, line=ln,
                              price=p, kind=kind, source="x", captured_at=KICKOFF - timedelta(minutes=mins))
               for i, (book, kind, sel, ln, p, mins) in enumerate(rows, start=start)])
    s.flush()


def test_pinnacle_before_kickoff_without_margin(s):
    mt = match(s)
    odds(s, mt, [
        ("pinnacle", "live", "under", 2.5, 1.70, 600), ("pinnacle", "live", "over", 2.5, 2.10, 600),
        ("pinnacle", "live", "under", 2.5, 1.80, 14), ("pinnacle", "live", "over", 2.5, 2.00, 14),  # la última
        ("pinnacle", "live", "under", 2.5, 1.50, -30),  # ya empezado: no cuenta
        ("bet365", "closing", "under", 2.5, 1.75, 0), ("bet365", "closing", "over", 2.5, 2.00, 0),
    ])
    fair, book, at = picks.closing_reference(s, mt, "ou_goals_home", "under", 2.5)
    p_under = oddsmath.devig([1.80, 2.00])[0]
    assert book == "pinnacle" and fair == pytest.approx(1 / p_under, abs=1e-3)
    assert at.replace(tzinfo=UTC) == KICKOFF - timedelta(minutes=14)


def test_falls_back_when_a_side_is_missing(s):
    mt = match(s)
    # Pinnacle solo tiene un lado de esa línea: no se puede quitar el margen; queda el cierre de bet365
    odds(s, mt, [("pinnacle", "live", "under", 2.5, 1.80, 14), ("pinnacle", "live", "over", 1.5, 1.40, 14),
                 ("bet365", "closing", "under", 2.5, 1.75, 0), ("bet365", "closing", "over", 2.5, 2.00, 0)])
    assert picks.closing_reference(s, mt, "ou_goals_home", "under", 2.5)[1] == "bet365"
    assert picks.closing_reference(s, mt, "ou_goals_home", "under", 3.5) is None


def test_btts_without_margin():
    rows = [m.OddsSnapshot(bookmaker="pinnacle", market="btts", selection=sel, line=None, price=p)
            for sel, p in (("yes", 1.80), ("no", 2.05))]
    assert book_fair_prob(rows, "pinnacle", "btts", "no", None) == pytest.approx(oddsmath.devig([1.80, 2.05])[1])


