"""football-data y BSD hablan de los mismos equipos y partidos con otros nombres y otras fechas: nada se repite."""

from datetime import UTC, timedelta

import pytest
from sqlalchemy import select
from test_lotes import (  # noqa: F401
    AHORA,
    JUGADO,
    PROXIMO,
    calendario,
    cuota,
    detalle,
    enviar,
    fila,
    interno,
    lote,
    partido,
    resultados,
    s,
)

from apuestas.core import names
from apuestas.core.competitions import COMPETITIONS
from apuestas.db import models as m
from apuestas.ingest import store
from apuestas.services import queries


def proxima(inicio=PROXIMO, **cambio) -> dict:
    return fila(inicio=inicio, gl=None, gv=None, stats={}, odds=[cuota(kind="opening")]) | cambio


def cuotas(*filas) -> dict:
    return lote("cuotas", {"rows": list(filas)})


def partidos(s) -> list[m.Match]:  # noqa: F811
    s.expire_all()
    return list(s.scalars(select(m.Match)))


def equipos(s, parte: str) -> list[str]:  # noqa: F811
    return list(s.scalars(select(m.Team.name).where(m.Team.name.like(f"%{parte}%"))))


# --------------------------------------------------------------------------- el mismo partido


def test_el_resultado_completa_el_partido_que_estaba_por_jugar(interno, s):  # noqa: F811
    for cuerpo in (cuotas(proxima()), cuotas(proxima()), resultados(fila(inicio=PROXIMO, gl=0, gv=0))):
        enviar(interno, cuerpo)
    (mt,) = partidos(s)
    assert (mt.status, mt.home_goals) == ("finished", 0)


@pytest.mark.parametrize("retraso", [timedelta(hours=2), timedelta(days=20)])
def test_un_partido_aplazado_cambia_de_fecha(interno, s, retraso):  # noqa: F811
    enviar(interno, cuotas(proxima()))
    enviar(interno, cuotas(proxima(PROXIMO + retraso)))
    (mt,) = partidos(s)
    assert mt.kickoff_utc == PROXIMO + retraso


def test_un_aplazado_que_se_juega_semanas_despues_se_completa(interno, s):  # noqa: F811
    enviar(interno, cuotas(proxima()))
    enviar(interno, resultados(fila(inicio=PROXIMO + timedelta(days=20), gl=3, gv=0)))
    (mt,) = partidos(s)
    assert (mt.status, mt.kickoff_utc) == ("finished", PROXIMO + timedelta(days=20))


def test_aplazado_en_bsd_y_luego_con_fecha_nueva(interno, s):  # noqa: F811
    enviar(interno, calendario(partido(1, PROXIMO, "postponed")))
    assert partidos(s)[0].status == "postponed"
    enviar(interno, calendario(partido(1, PROXIMO + timedelta(days=30), "scheduled")))
    (mt,) = partidos(s)
    assert (mt.status, mt.kickoff_utc) == ("scheduled", PROXIMO + timedelta(days=30))


def test_football_data_con_otra_fecha_para_uno_ya_jugado_no_lo_repite(interno, s):  # noqa: F811
    enviar(interno, calendario(partido()))
    enviar(interno, resultados(fila(inicio=JUGADO - timedelta(days=3))))
    assert len(partidos(s)) == 1


def test_jugado_dos_meses_despues_es_el_mismo_donde_cada_pareja_se_cruza_una_vez(interno, s):  # noqa: F811
    """Rayo-Athletic de 2026-27: football-data dejó la fecha original (10-10) y BSD la de verdad (9-12)."""
    antes = fila(inicio=JUGADO - timedelta(days=60))
    enviar(interno, resultados(antes))
    (viejo,) = partidos(s)
    enviar(interno, calendario(partido()))
    enviar(interno, resultados(antes))  # football-data lo repite cada día
    (mt,) = partidos(s)
    assert (mt.id, mt.bsd_id, mt.kickoff_utc.replace(tzinfo=UTC)) == (viejo.id, 1, JUGADO)


# --------------------------------------------------------------------------- el mismo equipo


def test_los_clubes_se_reconocen_antes_de_crear_los_partidos_que_football_data_no_trae(interno, s):  # noqa: F811
    """El 15-12-2026 la eliminatoria de ascenso llegaba antes que la liga y creaba otro club."""
    enviar(interno, resultados(fila("Bochum", "Chelsea")))
    club = (10, "VfL Bochum 1848")
    enviar(interno, calendario(partido(9, PROXIMO, "scheduled", local=(77, "Fortuna Düsseldorf"), visitante=club), partido(local=club)))
    assert equipos(s, "Bochum") == ["VfL Bochum 1848"] and len(partidos(s)) == 2


def test_un_club_visto_antes_en_una_eliminatoria_se_reconoce_en_otra_temporada(interno, s):  # noqa: F811
    """Elversberg: en la eliminatoria de 2025 solo está en BSD; en 2026 sube y football-data lo llama de otra forma."""
    enviar(interno, resultados(fila("Elversberg", "Chelsea")))
    club = (10, "SV 07 Elversberg")
    temporadas = {"2025": [partido(9, JUGADO - timedelta(days=300), local=(77, "Heidenheim"), visitante=club)], "2026": [partido(local=club)]}
    enviar(interno, lote("calendario", {"competition": "EPL", "seasons": temporadas}))
    assert equipos(s, "Elversberg") == ["SV 07 Elversberg"]


@pytest.mark.parametrize("fdco, completo", [
    ("Brest", "Stade Brestois"), ("Santander", "Real Racing Club"), ("Guimaraes", "Vitória SC"),
    ("Salzburg", "Red Bull Salzburg"), ("Austria Vienna", "FK Austria Wien"), ("Tromso", "Tromsø IL"),
    ("St. Gallen", "FC St. Gallen 1879"), ("Lausanne", "FC Lausanne-Sport"), ("Wisla", "Wisła Kraków"), ("Kalmar", "Kalmar FF"),
    ("Goteborg", "IFK Göteborg"), ("Mjallby", "Mjällby AIF"), ("Sepsi Sf. Gheorghe", "Sepsi OSK Sfântu Gheorghe"),
    ("Farul Constanta", "FCV Farul Constanța"), ("CFR Cluj", "CFR 1907 Cluj"), ("Corvinul", "FC Corvinul Hunedoara"),
    ("KuPS", "Kuopion Palloseura"), ("U. Cluj", "FC Universitatea Cluj"), ("Aris", "Aris Thessaloniki")])
def test_clubes_con_otro_nombre_son_el_mismo(fdco, completo):
    assert names.similarity(fdco, completo) == 100


def test_clubes_que_solo_se_parecen_siguen_separados():
    for a, b in (("Aris", "Aris Limassol"), ("Wisla Plock", "Wisła Kraków"), ("Lausanne Ouchy", "FC Lausanne-Sport"),
                 ("CFR Cluj", "FC Universitatea Cluj"), ("Dundee", "Dundee United"), ("Hibernian", "Hibernians")):
        assert names.team_key(a) != names.team_key(b)


def test_los_clasicos_se_encuentran_llame_como_llame_la_fuente_al_club(s):  # noqa: F811
    s.add_all([m.Team(name=n, country="England") for n in ("Liverpool FC", "Man United")])
    s.flush()
    store.ensure_rivalries(s)
    assert s.scalar(select(m.Rivalry.name)) == "Clásico del noroeste"


# --------------------------------------------------------------------------- lo demás


def test_las_alineaciones_y_bajas_viejas_dejan_de_contar(interno, s):  # noqa: F811
    """Si la fuente falla días enteros, lo que dijo deja de valer. Las bajas puestas a mano se quedan."""
    enviar(interno, calendario(partido(1, PROXIMO, "scheduled")))
    (mt,) = partidos(s)
    enviar(interno, detalle(mt.id, jugado=False))
    (mt,) = partidos(s)
    s.add(m.Availability(player_id=s.scalar(select(m.Player.id)), team_id=mt.away_team_id, kind="injury", source="manual",
                         last_seen_at=AHORA - timedelta(days=30)))
    store.expire_stale(s)
    assert mt.lineup_status == "predicted"  # recién bajada: vale
    mt.details_fetched_at = AHORA - store.STALE_LINEUP - timedelta(hours=1)
    s.scalar(select(m.Availability).where(m.Availability.source == "bsd")).last_seen_at = AHORA - store.STALE_ABSENCE - timedelta(hours=1)
    s.flush()
    store.expire_stale(s)
    s.flush()
    assert mt.lineup_status is None and s.scalar(select(m.Lineup.id)) is None
    assert [a.source for a in s.scalars(select(m.Availability).where(m.Availability.active.is_(True)))] == ["manual"]


def test_el_escudo_viene_de_bsd(s, monkeypatch):  # noqa: F811
    equipo, pedidos = store.resolve_team(s, "bsd", "204", "Hull City", "England"), []
    s.commit()

    class Cliente:
        def get_bytes(self, url, ttl):
            pedidos.append(url)
            return b"png"

    from contextlib import nullcontext

    monkeypatch.setattr(queries, "session_scope", lambda: nullcontext(s))
    monkeypatch.setattr("apuestas.ingest.http.client", Cliente)
    assert queries.team_logo(equipo.id) == b"png" and pedidos == ["https://sports.bzzoiro.com/img/team/204/"]


def test_cada_competicion_con_detalle_esta_en_bsd():
    assert all(c.bsd_id for c in COMPETITIONS.values() if c.tier == "full" or c.fotmob_stats)
