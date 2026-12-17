"""Nombres de equipos y personas, temporadas y fuerza de los equipos. Leer cada fuente se prueba en ms-carga-datos."""

from datetime import date

import pytest

from apuestas.core import names
from apuestas.core.competitions import season_label, season_start_year
from apuestas.models import ratings


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Man City", "Manchester City", True),
        ("Nott'm Forest", "Nottingham Forest", True),
        ("Ath Bilbao", "Athletic Club", True),
        ("Alaves", "Deportivo Alavés", True),
        ("Bayern Munich", "Bayern München", True),
        ("M'gladbach", "Borussia Mönchengladbach", True),
        ("Dundee", "Dundee United", False),
        ("Paris FC", "Paris Saint-Germain", False),
        ("Manchester City", "Manchester United", False),
        ("Real Madrid", "Real Sociedad", False),
        # Ligas extra de football-data frente a FotMob
        ("Bodo/Glimt", "Bodø/Glimt", True),
        ("Nordsjaelland", "Nordsjælland", True),
        ("Jagiellonia", "Jagiellonia Białystok", True),
        ("SK Rapid", "Rapid Wien", True),
        ("FC Copenhagen", "FC København", True),
        ("Lausanne", "Lausanne Ouchy", False),
        ("U Craiova 1948", "Universitatea Craiova", False),
    ],
)
def test_team_name_matching(a, b, same):
    assert (names.similarity(a, b) >= 90) is same


def test_person_similarity():
    assert names.person_similarity("T Bramall", "Thomas Bramall") >= 90
    assert names.person_similarity("J Smith", "Anthony Taylor") < 80


def test_season_helpers():
    assert season_start_year(date(2026, 10, 19)) == 2026
    assert season_start_year(date(2027, 3, 1)) == 2026
    assert season_label(2026) == "2026-27"
    assert season_label(2026, calendar_year=True) == "2026"


def test_ratings_recover_strengths():
    import random

    random.seed(1)
    teams = list(range(6))
    true_att = {0: 0.5, 1: 0.2, 2: 0.0, 3: 0.0, 4: -0.2, 5: -0.5}
    obs = []
    for _k in range(400):
        h, a = random.sample(teams, 2)
        import math

        lh = math.exp(0.2 + 0.25 + true_att[h])
        la = math.exp(0.2 + true_att[a])
        obs.append(ratings.MatchObs(h, a, date(2026, 1, 1), lh, la))  # medias exactas (cuasi-Poisson)
    model = ratings.fit(obs, date(2026, 1, 2), half_life_days=10_000, l2=0.01)
    assert model.attack[0] > model.attack[2] > model.attack[5]
    assert model.home_adv == pytest.approx(0.25, abs=0.02)
