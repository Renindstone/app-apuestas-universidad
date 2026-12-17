"""Fallos de la auditoría de código del 26-10-2026: el archivo de temporadas."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from apuestas.archive import seasons
from apuestas.db import models as m
from apuestas.ingest import store

KICKOFF = datetime(2026, 10, 20, 19, 0, tzinfo=UTC)


@pytest.fixture
def engine():
    eng = create_engine("sqlite://")
    m.Base.metadata.create_all(eng)
    return eng


@pytest.fixture
def s(engine):
    with Session(engine) as session:
        yield session


def match(s, status="finished", season_year=2026):
    comp = store.ensure_competitions(s)["EPL"]
    season = store.get_season(s, comp, season_year)
    a, b = m.Team(name=f"A{season_year}{status}"), m.Team(name=f"B{season_year}{status}")
    s.add_all([a, b])
    s.flush()
    mt = m.Match(competition_id=comp.id, season_id=season.id, kickoff_utc=KICKOFF, home_team_id=a.id,
                 away_team_id=b.id, status=status, home_goals=2, away_goals=1)
    s.add(mt)
    s.flush()
    return mt


# --------------------------------------------------------------------------- 5: archivo de temporadas


def odd(i, mt, kind, minutes, sel="over"):
    return m.OddsSnapshot(id=i, match_id=mt.id, bookmaker="bet365", market="ou_goals", selection=sel, line=2.5,
                          price=1.9, kind=kind, source="fdco", captured_at=KICKOFF - timedelta(minutes=minutes))


def test_poda_de_cuotas_deja_primera_ultima_apertura_y_cierre(s, engine, monkeypatch):
    monkeypatch.setattr(seasons, "get_engine", lambda: engine)
    mt = match(s)
    s.add_all([odd(1, mt, "opening", 500), odd(2, mt, "live", 400), odd(3, mt, "live", 300), odd(4, mt, "live", 200),
               odd(5, mt, "live", 100), odd(6, mt, "closing", 5), odd(7, mt, "live", 300, sel="under")])
    s.commit()
    assert seasons.prune_odds(mt.season_id) in (2, -1)  # SQLite no cuenta un DELETE con WITH; PostgreSQL sí
    left = sorted(s.scalars(select(m.OddsSnapshot.id)))
    assert left == [1, 2, 5, 6, 7]


def test_exporta_la_temporada_fria_y_borra_el_detalle(s, engine, monkeypatch, tmp_path):
    @contextmanager
    def scope():
        with Session(engine) as sess:
            yield sess
            sess.commit()

    monkeypatch.setattr(seasons, "get_engine", lambda: engine)
    monkeypatch.setattr(seasons, "session_scope", scope)
    monkeypatch.setattr(type(seasons.get_settings()), "archive_dir", property(lambda _self: tmp_path))
    mt = match(s, season_year=2022)
    p = m.Player(name="Viejo")
    s.add(p)
    s.flush()
    s.add_all([odd(1, mt, "closing", 5), m.Lineup(match_id=mt.id, team_id=mt.home_team_id, player_id=p.id,
                                                  status="confirmed", is_starter=True),
               m.TeamMatchStats(match_id=mt.id, team_id=mt.home_team_id, is_home=True, goals=2)])
    s.commit()
    out = seasons.export_cold(mt.season_id)
    assert out["odds_snapshot"] == 1 and out["lineup"] == 1 and out["match"] == 1
    folder = tmp_path / mt.season.label / "EPL"
    assert len(pd.read_parquet(folder / "lineup.parquet")) == 1
    s.expire_all()
    assert s.scalars(select(m.OddsSnapshot)).all() == [] and s.scalars(select(m.Lineup)).all() == []
    assert s.scalars(select(m.TeamMatchStats)).all() != [] and s.get(m.Season, mt.season_id).storage_tier == "cold"
