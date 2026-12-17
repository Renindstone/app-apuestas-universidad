"""Qué se baja: cada descarga queda anotada y deja sus lotes; si algo falla, lo demás sigue."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app import descargas
from app.competiciones import COMPETICIONES
from app.config import ajustes
from app.modelos import Ejecucion, Lote, Sesion
from sqlalchemy import select
from test_fuentes import CSV, EXTRA, JUGADORES, alineaciones, evento

N_LIGAS = sum(bool(c.fd or c.fd_extra) for c in COMPETICIONES)


def todos(modelo) -> list:
    with Sesion() as s:
        return list(s.scalars(select(modelo).order_by(modelo.orden if modelo is Lote else modelo.id)))


@pytest.fixture
def fuentes(red, reloj):
    """Las dos fuentes contestan bien. `fuentes[ruta] = código` hace fallar una ruta que contenga ese texto."""
    fallos = {}

    def contestar(r):
        ruta = r.url.path
        for texto, codigo in fallos.items():
            if texto in ruta:
                if codigo == "cae":
                    raise httpx.ConnectError("refused", request=r)
                return httpx.Response(codigo)
        if r.url.host == "www.football-data.co.uk":
            return httpx.Response(200, text=EXTRA if "/new/" in ruta else CSV)
        datos = {"seasons": {"seasons": [{"id": 7, "year": a} for a in (2026, 2025)]}, "lineups": alineaciones(), "player-stats": JUGADORES, "stats": {"stats": {"home": {"fouls": 9}}},
                 "events": {"results": [evento()], "next": None}}
        ultimo = ruta.rstrip("/").split("/")[-1]
        return httpx.Response(200, json=datos.get(ultimo, evento(estado="notstarted")))

    red.contesta = staticmethod(contestar)
    return fallos


def test_resultados_deja_un_lote_por_liga(fuentes):
    assert descargas.resultados([2026]) > 0
    lotes = todos(Lote)
    assert len(lotes) == len(todos(Ejecucion)) == N_LIGAS and {x.tipo for x in lotes} == {"resultados"}
    epl = lotes[0]
    assert (epl.contenido["competition"], list(epl.contenido["seasons"]), epl.contenido["seasons"]["2026"][0]["home"]) == ("EPL", ["2026"], "Arsenal")
    e = todos(Ejecucion)[0]
    assert (e.fuente, e.tarea, e.estado, e.filas, e.peticiones, e.fin is not None, epl.ejecucion_id) == ("fdco", "EPL 2026", "ok", 1, 1, True, e.id)


def test_varias_temporadas_van_en_el_mismo_lote(fuentes, red):
    descargas.resultados([2024, 2025, 2026])
    lotes = {x.contenido["competition"]: x.contenido["seasons"] for x in todos(Lote)}
    assert list(lotes["EPL"]) == ["2024", "2025", "2026"]
    assert list(lotes["NOR"]) == ["2025", "2026"]  # en un solo archivo, y solo las que trae
    assert sum("/new/NOR" in r.url.path for r in red.pedidas) == 1


def test_una_temporada_que_no_existe_se_salta(fuentes):
    fuentes["2425/E0"] = 404
    descargas.resultados([2024, 2026])
    assert list(todos(Lote)[0].contenido["seasons"]) == ["2026"] and todos(Ejecucion)[0].estado == "ok"


def test_una_liga_que_falla_no_detiene_a_las_demas(fuentes):
    fuentes["E0"] = 500
    descargas.resultados([2026])
    estados = [e.estado for e in todos(Ejecucion)]
    assert estados == ["error", *["ok"] * (N_LIGAS - 1)] and len(todos(Lote)) == N_LIGAS - 1
    assert "500" in todos(Ejecucion)[0].error


def test_un_lote_vacio_no_se_crea(red, reloj):
    red.contesta = staticmethod(lambda _r: httpx.Response(200, text="Div,Date,HomeTeam,AwayTeam\n"))
    assert descargas.cuotas() == 0
    assert todos(Lote) == [] and todos(Ejecucion)[0].estado == "ok"


def test_calendarios_y_cuotas(fuentes):
    descargas.calendarios([2026])
    ligas = [x.contenido["competition"] for x in todos(Lote)]
    assert ligas[:2] == ["EPL", "BUN"] and "UNL" in ligas and "WC" not in ligas  # el Mundial no tiene edición esa temporada
    assert descargas.cuotas() == 1 and todos(Lote)[-1].tipo == "cuotas"


def test_sin_clave_de_bsd_solo_se_baja_football_data(fuentes, red, monkeypatch):
    monkeypatch.setattr(ajustes, "bsd_clave", "")
    assert descargas.calendarios([2026]) == descargas.detalles([pendiente(1)], None) == 0
    assert red.pedidas == [] and todos(Ejecucion) == []


def test_si_bsd_rechaza_la_clave_no_se_insiste(fuentes, red):
    fuentes["api/v2"] = 401
    descargas.calendarios([2026])
    assert len(red.pedidas) == 1 and [e.estado for e in todos(Ejecucion)] == ["error"]
    assert descargas.resultados([2026]) > 0  # football-data sigue


# --------------------------------------------------------------------------- detalles


def pendiente(id, jugado=True) -> dict:
    inicio = "2026-12-13T20:00:00+00:00"
    sabido = {"id": id, "kickoff_utc": inicio, "home_id": 10, "home_name": "A", "away_id": 20, "away_name": "B", "round": None, "status": "finished",
              "home_goals": 2, "away_goals": 1, "home_goals_ht": None, "away_goals_ht": None, "referee": None, "referee_country": None}
    return {"match_id": id * 100, "bsd_id": id, "kickoff_utc": inicio, "stats_only": False, "known": sabido if jugado else None}


def test_un_lote_por_partido(fuentes):
    assert descargas.detalles([pendiente(1), pendiente(2, jugado=False)], None) == 2
    uno, dos = todos(Lote)
    assert (uno.tipo, uno.contenido["match_id"], uno.contenido["detail"]["finished"], dos.contenido["detail"]["finished"]) == ("detalle", 100, True, False)
    (e,) = todos(Ejecucion)
    assert (e.tarea, e.filas, e.peticiones) == ("detalle de 2 partidos", 2, 5)


def test_un_partido_que_falla_no_detiene_a_los_demas(fuentes):
    fuentes["/events/1/"] = 500
    assert descargas.detalles([pendiente(1), pendiente(2)], None) == 1
    (e,) = todos(Ejecucion)
    assert (e.estado, e.filas) == ("error", 1) and "1 de 2" in e.error and [x.contenido["match_id"] for x in todos(Lote)] == [200]


def test_si_la_fuente_se_cae_a_mitad_lo_bajado_se_queda(fuentes, red):
    fuentes["/events/2/"] = "cae"
    assert descargas.detalles([pendiente(1), pendiente(2), pendiente(3)], None) == 1
    assert len(todos(Lote)) == 1 and not any("/events/3/" in r.url.path for r in red.pedidas)


# --------------------------------------------------------------------------- el cupo de BSD


def test_al_llegar_al_tope_bsd_espera_y_football_data_sigue(fuentes, red, monkeypatch):
    monkeypatch.setattr(ajustes, "bsd_max_dia", 7)
    assert descargas.detalles([pendiente(i) for i in range(1, 6)], None) == 2  # a 3 cada uno, el tercero no cabe
    assert len(red.pedidas) == 7 and "7 peticiones" in todos(Ejecucion)[0].error
    assert descargas.calendarios([2026]) == 0 and len(red.pedidas) == 7
    assert descargas.cuotas() == 1


def test_el_tope_se_renueva_a_las_00_00_utc(fuentes, red, reloj, monkeypatch):
    monkeypatch.setattr(ajustes, "bsd_max_dia", 3)
    reloj.hora = datetime(2026, 12, 16, 23, 59, tzinfo=UTC)  # las 18:59 en Lima
    assert descargas.detalles([pendiente(1)], None) == 1 and descargas.detalles([pendiente(2)], None) == 0
    reloj.hora += timedelta(minutes=1)
    assert descargas.detalles([pendiente(2)], None) == 1
    assert descargas.gastadas_hoy() == 3


def test_lo_que_sale_de_la_cache_no_gasta_cupo(fuentes):
    for _ in range(2):
        descargas.detalles([pendiente(1)], None)
    assert [e.peticiones for e in todos(Ejecucion)] == [3, 0] and len(todos(Lote)) == 2  # se entrega igual


def test_los_reintentos_tambien_cuentan(fuentes):
    fuentes["/events/1/"] = 500
    descargas.detalles([pendiente(1)], None)
    assert todos(Ejecucion)[0].peticiones == 3
