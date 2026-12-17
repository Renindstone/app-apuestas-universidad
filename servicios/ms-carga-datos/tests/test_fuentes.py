"""Lo que se lee de cada fuente, con respuestas de ejemplo de las dos."""

import importlib.util
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from app import bsd, cliente, datos, football_data
from app.competiciones import COMPETICIONES
from app.datos import FMMatch

CSV = (
    "﻿Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,Referee,HxG,AxG,HS,AS,HST,AST,HF,AF,HC,AC,"
    "HY,AY,HR,AR,B365H,B365D,B365A,BFEH,BFED,BFEA,B365>2.5,B365<2.5,AHh,B365AHH,B365AHA,B365CH,B365CD,B365CA\n"
    "E0,21/08/2026,20:00,Arsenal,Coventry,3,0,H,2,0,H,T Bramall,1.88,0.2,20,4,6,1,10,13,8,2,1,1,0,0,"
    "1.2,7,13,1.23,7.4,18,1.57,2.38,-2,2.03,1.78,1.18,7.5,13\n")
EXTRA = (
    "Country,League,Season,Date,Time,Home,Away,HG,AG,Res,PSCH,PSCD,PSCA,MaxCH,MaxCD,MaxCA,AvgCH,AvgCD,AvgCA,B365CH,B365CD,B365CA\n"
    "Norway,Eliteserien,2025,26/10/2025,17:00,Bodo/Glimt,Ham-Kam,4,0,H,1.14,8.5,17,1.18,9,19,1.15,8,15,1.14,8,15\n"
    "Austria,Bundesliga,2026/2027,11/10/2026,16:00,LASK,SK Rapid,0,2,A,,,,1.91,4,3.7,1.88,3.8,3.37,1.86,3.75,3.7\n")


def test_una_fila_de_football_data():
    (r,) = football_data.parse_csv(CSV)
    assert r.kickoff_utc == datetime(2026, 8, 21, 19, tzinfo=UTC)  # las 20:00 del verano inglés
    assert (r.div, r.home_goals, r.stats["home"]["shots"], r.stats["away"]["corners"], r.stats["home"]["xg"]) == ("E0", 3, 20, 2, 1.88)
    cuotas = {(o.bookmaker, o.market, o.selection, o.line, o.kind): o.price for o in r.odds}
    assert cuotas["bet365", "1x2", "home", None, "opening"] == 1.2 and cuotas["bet365", "1x2", "home", None, "closing"] == 1.18
    assert cuotas["bet365", "ah", "home", -2.0, "opening"] == 2.03 and cuotas["bet365", "ah", "away", 2.0, "opening"] == 1.78
    assert cuotas["betfair_ex", "1x2", "away", None, "opening"] == 18


def test_una_liga_extra_por_temporadas(red):
    red.contesta = staticmethod(lambda _r: httpx.Response(200, text=EXTRA))
    r = football_data.liga_extra("NOR", {2025, 2026})
    assert str(red.pedidas[0].url) == "https://www.football-data.co.uk/new/NOR.csv"
    assert {ano: (f[0].home, f[0].away) for ano, f in r.items()} == {2025: ("Bodo/Glimt", "HamKam"), 2026: ("LASK", "SK Rapid")}
    assert all(o.kind == "closing" for o in r[2025][0].odds) and not any(o.bookmaker == "pinnacle" for o in r[2026][0].odds)
    assert list(football_data.liga_extra("NOR", {2026})) == [2026]


def test_la_direccion_de_cada_temporada(red):
    red.contesta = staticmethod(lambda _r: httpx.Response(200, content=CSV.encode()))
    for ano in (2026, 2023, 1999):
        football_data.temporada("E0", ano, actual=False)
    assert [r.url.path for r in red.pedidas] == ["/mmz4281/2627/E0.csv", "/mmz4281/2324/E0.csv", "/mmz4281/9900/E0.csv"]


def test_lo_descargado_viaja_como_json():
    (r,) = football_data.parse_csv(CSV)
    j = datos.a_json(r)
    assert j["kickoff_utc"] == "2026-08-21T19:00:00+00:00" and j["odds"][0]["bookmaker"] == "bet365"


# --------------------------------------------------------------------------- BSD


def evento(id=1, estado="finished", **cambio) -> dict:
    return {"id": id, "event_date": "2026-12-13T20:00:00+00:00", "status": estado, "replaced_by": None, "round_number": 16, "home_team_id": 10,
            "home_team": "Manchester United", "away_team_id": 20, "away_team": "Chelsea", "home_score": 2, "away_score": 1, "home_score_ht": 1,
            "away_score_ht": 0, "referee_id": None, "home_coach": {"name": "Ana Local"}, "away_coach": None} | cambio


def once(equipo, primero) -> dict:
    return {"team_id": equipo, "formation": "4-4-2",
            "players": [{"id": primero + i, "name": f"Jugador {primero + i}", "position": p, "jersey_number": i + 1} for i, p in enumerate("GDDDDMMMMFF")],
            "substitutes": [{"id": primero + 11, "name": "Suplente", "position": "M", "jersey_number": 12}]}


def alineaciones(estado="confirmed") -> dict:
    return {"lineup_status": estado, "lineups": {"home": once(10, 100), "away": once(20, 200)},
            "unavailable_players": {"home": [{"id": 150, "name": "Lesionado", "status": "injured", "reason": "Knee_Injury"}], "away": []}}


ESTADISTICAS = {"stats": {"home": {"total_shots": 11, "expected_goals": 1.37}, "away": {"total_shots": 21}}}
JUGADORES = {"player_stats": [{"player_id": 110, "team_id": 10, "minutes_played": 90, "goals": 1, "market_value_eur": 16_000_000}]}


@pytest.fixture
def bsd_contesta(red):
    """Respuestas de BSD por ruta; lo que no está, 404."""
    rutas = {}

    def contestar(r):
        valor = rutas.get(r.url.path.removeprefix("/api/v2"))
        return httpx.Response(404) if valor is None else httpx.Response(200, json=valor)

    red.contesta = staticmethod(contestar)
    return rutas


def test_el_calendario_de_bsd(bsd_contesta, red):
    bsd_contesta |= {"/leagues/1/seasons/": {"seasons": [{"id": 7, "year": 2026}, {"id": 6, "year": 2025}]}, "/referees/5/": {"name": "M Oliver", "country": "England"},
                     "/events/": {"results": [evento(referee_id=5), evento(2, "postponed"), evento(3, replaced_by=9), evento(4, home_team_id=None),
                                              evento(5, "finished", home_score=None), evento(6, "unresolved")], "next": None}}
    r = bsd.calendario(1, 2026, actual=True)
    assert [(x.id, x.status, x.home_goals) for x in r] == [(1, "finished", 2), (2, "postponed", None), (5, "scheduled", None), (6, "cancelled", None)]
    assert (r[0].referee, r[0].referee_country) == ("M Oliver", "England")
    assert red.pedidas[0].headers["authorization"] == "Token clave-secreta" and dict(red.pedidas[1].url.params)["season_id"] == "7"


def test_el_calendario_sigue_las_paginas(red):
    def contestar(r):
        if "seasons" in r.url.path:
            return httpx.Response(200, json={"seasons": [{"id": 7, "year": 2026}]})
        salto = int(r.url.params["offset"])
        return httpx.Response(200, json={"results": [evento(salto + 1)], "next": "si" if salto < 400 else None})

    red.contesta = staticmethod(contestar)
    assert [x.id for x in bsd.calendario(1, 2026, actual=True)] == [1, 201, 401]


CONOCIDO = FMMatch(1, datetime(2026, 12, 13, 20, tzinfo=UTC), 10, "Manchester United", 20, "Chelsea", "16", "finished", 2, 1)


def test_el_detalle_de_un_partido_jugado_son_tres_peticiones(bsd_contesta, red):
    bsd_contesta |= {"/events/1/lineups/": alineaciones(), "/events/1/stats/": ESTADISTICAS, "/events/1/player-stats/": JUGADORES}
    d = bsd.detalle(1, CONOCIDO, None)
    assert len(red.pedidas) == 3 and (d.finished, d.home_goals, d.lineup_type) == (True, 2, "confirmed")
    assert d.team_stats == {10: {"shots": 11.0, "xg": 1.37}, 20: {"shots": 21.0}} and d.player_stats[110]["goals"] == 1.0
    titulares = [p for p in d.players if p.is_starter and p.team_id == 10]
    assert [p.position for p in titulares] == ["GK", *["DF"] * 4, *["MF"] * 4, *["FW"] * 2] and len({(p.x, p.y) for p in titulares}) == 11
    assert next(p for p in d.players if p.id == 110).market_value == 16_000_000 and len(d.players) == 24
    json = datos.a_json(d)
    assert json["team_stats"]["10"]["shots"] == 11.0 and json["players"][0]["team_id"] == 10


def test_el_detalle_de_uno_por_jugar(bsd_contesta):
    bsd_contesta |= {"/events/1/": evento(estado="notstarted"), "/events/1/lineups/": alineaciones("predicted")}
    d = bsd.detalle(1, None, 0)
    assert (d.finished, d.home_goals, d.lineup_type, d.team_info[10]) == (False, None, "predicted", {"formation": "4-4-2", "coach": "Ana Local"})
    assert [(u.name, u.kind, u.reason) for u in d.unavailable] == [("Lesionado", "injury", "Knee Injury")] and d.team_stats == {}


def test_solo_estadisticas_no_pide_alineaciones(bsd_contesta, red):
    bsd_contesta["/events/1/stats/"] = ESTADISTICAS
    d = bsd.detalle(1, CONOCIDO, None, stats_only=True)
    assert len(red.pedidas) == 1 and d.players == [] and d.team_stats[20] == {"shots": 21.0}


@pytest.mark.parametrize("sin_id", [None, 0])
def test_un_suplente_sin_identificar_se_deja_fuera(bsd_contesta, sin_id):
    """No se sabe quién es, y dos juntos pasarían por la misma persona."""
    a, nadie = alineaciones(), {"id": sin_id, "name": "R. Lima", "position": "M", "jersey_number": 70, "status": "injured"}
    for lado in ("home", "away"):
        a["lineups"][lado]["substitutes"].append(nadie)
        a["unavailable_players"][lado].append(nadie)
    bsd_contesta |= {"/events/1/lineups/": a, "/events/1/player-stats/": {"player_stats": [*JUGADORES["player_stats"], {"player_id": sin_id, "team_id": 10}]}}
    d = bsd.detalle(1, CONOCIDO, None)
    assert len(d.players) == 24 and [u.id for u in d.unavailable] == [150] and list(d.player_stats) == [110]


# --------------------------------------------------------------------------- las ligas


def test_las_competiciones_son_las_del_nucleo():
    """Los servicios no comparten código: si una liga cambia en un lado y no en el otro, esta prueba avisa."""
    archivo = Path(__file__).resolve().parents[3] / "src/apuestas/core/competitions.py"
    spec = importlib.util.spec_from_file_location("competiciones_del_nucleo", archivo)
    nucleo = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = nucleo  # dataclasses lo busca ahí
    spec.loader.exec_module(nucleo)

    def ano_bsd(c, ano):  # en los torneos de selecciones, BSD usa el año en que se juegan
        if c.fotmob_seasons is None:
            return ano
        etiqueta = c.fotmob_seasons.get(ano)
        return etiqueta and int(etiqueta[-4:] if c.tier == "light" else etiqueta[:4])

    anos = range(2022, 2030)
    suyas = {c.code: (c.fd_code, c.fd_extra, c.bsd_id, c.calendar_year, [ano_bsd(c, a) for a in anos]) for c in nucleo.COMPETITIONS.values()}
    assert {c.codigo: (c.fd, c.fd_extra, c.bsd, c.por_ano, [c.ano_bsd(a) for a in anos]) for c in COMPETICIONES} == suyas


@pytest.mark.parametrize("contenido", [b"<html>Volvemos pronto</html>", b""])
def test_una_pagina_de_mantenimiento_no_pasa_por_una_temporada_vacia(red, contenido):
    """Guardada para siempre, dejaría a esa liga sin historial."""
    red.contesta = staticmethod(lambda r: httpx.Response(200, content=contenido))
    with pytest.raises(cliente.FuenteCaida, match="mantenimiento"):
        football_data.temporada("E0", 2024, actual=False)
    red.contesta = staticmethod(lambda r: httpx.Response(200, content=b"Div,Date,Time,HomeTeam,AwayTeam\nE0,21/08/2024,20:00,Arsenal,Chelsea\n"))
    assert len(football_data.temporada("E0", 2024, actual=False)) == 1


def test_un_partido_que_bsd_borro_se_dice_claro():
    with pytest.raises(ValueError, match="BSD ya no tiene ese partido"):  # sin preparar nada, todo es 404
        bsd.detalle(1, None, 0)
