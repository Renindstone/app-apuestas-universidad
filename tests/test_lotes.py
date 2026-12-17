"""Los lotes de ms-carga-datos: se guardan enteros, una sola vez, y sin repetir equipos ni partidos."""

import itertools
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.pool import StaticPool

from apuestas.api import app as api
from apuestas.api import interno_carga
from apuestas.config import get_settings
from apuestas.db import models as m
from apuestas.db.session import get_engine
from apuestas.ingest import lotes, store

AHORA = datetime.now(UTC).replace(microsecond=0)
JUGADO, PROXIMO = AHORA - timedelta(days=3), AHORA + timedelta(days=2)


@pytest.fixture
def s(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    # Los puntos de guardado de SQLite solo funcionan si la transacción la abre SQLAlchemy
    event.listen(engine, "connect", lambda con, _r: setattr(con, "isolation_level", None))
    event.listen(engine, "begin", lambda con: con.exec_driver_sql("BEGIN"))
    m.Base.metadata.create_all(engine)
    ids = itertools.count(1)

    def con_id(_mapper, _con, fila):  # ni suma solo las claves BigInteger
        fila.id = fila.id or next(ids)

    def con_zona(mt, _ctx):  # PostgreSQL sí devuelve la zona
        for campo in ("kickoff_utc", "details_fetched_at"):
            if getattr(mt, campo) is not None:
                set_committed_value(mt, campo, getattr(mt, campo).replace(tzinfo=UTC))

    with Session(engine) as session:

        @contextmanager
        def scope():
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

        monkeypatch.setattr(interno_carga, "session_scope", scope)
        event.listen(m.Match, "load", con_zona)
        event.listen(m.OddsSnapshot, "before_insert", con_id)
        yield session
        event.remove(m.Match, "load", con_zona)
        event.remove(m.OddsSnapshot, "before_insert", con_id)


@pytest.fixture
def interno(monkeypatch):
    monkeypatch.setattr(get_settings(), "clave_interna", "secreta")
    return TestClient(api.app, headers={"X-Clave-Interna": "secreta"})


def cuota(seleccion="home", precio=2.1, kind="closing") -> dict:
    return {"bookmaker": "bet365", "market": "1x2", "selection": seleccion, "line": None, "price": precio, "kind": kind}


def fila(local="Man United", visitante="Chelsea", gl=2, gv=1, inicio=JUGADO, **cambio) -> dict:
    return {"div": "E0", "kickoff_utc": inicio.isoformat(), "home": local, "away": visitante, "referee": None, "home_goals": gl, "away_goals": gv,
            "stats": {"home": {"shots": 11}, "away": {"shots": 9}}, "odds": [cuota(), cuota("away", 3.4)]} | cambio


def partido(id=1, inicio=JUGADO, estado="finished", local=(10, "Manchester United"), visitante=(20, "Chelsea"), **cambio) -> dict:
    return {"id": id, "kickoff_utc": inicio.isoformat(), "home_id": local[0], "home_name": local[1], "away_id": visitante[0],
            "away_name": visitante[1], "round": "16", "status": estado, "home_goals": 2 if estado == "finished" else None,
            "away_goals": 1 if estado == "finished" else None} | cambio


def lote(tipo, contenido, id=None, creado_en=None) -> dict:
    return {"id": str(id or uuid4()), "tipo": tipo, "contenido": contenido, "creado_en": creado_en and creado_en.isoformat()}


def resultados(*filas, liga="EPL") -> dict:
    return lote("resultados", {"competition": liga, "seasons": {"2026": list(filas)}})


def calendario(*partidos, liga="EPL") -> dict:
    return lote("calendario", {"competition": liga, "seasons": {"2026": list(partidos)}})


def contar(s, modelo) -> int:
    return s.scalar(select(func.count()).select_from(modelo))


def enviar(interno, cuerpo) -> dict:
    r = interno.post("/interno/carga/lotes", json=cuerpo)
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- una sola vez, y entero


def test_un_lote_repetido_no_se_guarda_dos_veces(interno, s):
    """El núcleo lo guardó y se apagó antes de contestar: ms-carga-datos lo vuelve a mandar con el mismo id."""
    cuerpo = resultados(fila())
    assert enviar(interno, cuerpo) == {"rows": 1, "repeated": False}
    assert enviar(interno, cuerpo) == {"rows": 0, "repeated": True}
    assert contar(s, m.Match) == 1 and contar(s, m.OddsSnapshot) == 2 and contar(s, m.ReceivedBatch) == 1


def test_si_falla_a_mitad_no_queda_nada_ni_se_da_por_recibido(interno, s, monkeypatch):
    cuerpo, guardar, veces = resultados(fila(), fila("Arsenal", "Everton")), lotes._apply_fd_row, []

    def falla_en_la_segunda(*a):
        veces.append(1)
        if len(veces) == 2:
            raise RuntimeError("se fue la luz")
        return guardar(*a)

    monkeypatch.setattr(lotes, "_apply_fd_row", falla_en_la_segunda)
    assert interno.post("/interno/carga/lotes", json=cuerpo).status_code == 500
    assert contar(s, m.Match) == 0 and contar(s, m.ReceivedBatch) == 0
    assert enviar(interno, cuerpo) == {"rows": 2, "repeated": False}  # al reenviarlo entra entero


def test_dos_envios_a_la_vez_del_mismo_lote(monkeypatch):
    """Contra PostgreSQL: el segundo espera al primero y no repite nada."""
    id, guardados = uuid4(), []
    monkeypatch.setitem(lotes._GUARDAR, "cuotas", lambda _s, c, _bajado: guardados.append(1) or len(c["rows"]))

    def mandar(_):
        with Session(get_engine()) as s, s.begin():
            return lotes.aplicar(s, lotes.Lote(id=id, tipo="cuotas", contenido={"rows": [1]}))

    m.ReceivedBatch.__table__.create(get_engine(), checkfirst=True)
    with ThreadPoolExecutor(4) as hilos:
        assert sorted(hilos.map(mandar, range(4)), key=str) == [1, None, None, None] and guardados == [1]
    with Session(get_engine()) as s, s.begin():
        s.delete(s.get(m.ReceivedBatch, id))


@pytest.mark.parametrize("cuerpo", [
    lote("otro", {}), lote("cuotas", {}), lote("resultados", {"competition": "XXX", "seasons": {}}), lote("calendario", {"competition": "XXX", "seasons": {}}),
    lote("cuotas", {"rows": [{"div": "E0"}]}), {"tipo": "cuotas", "contenido": {"rows": []}}, lote("cuotas", {"rows": []}, "no-es-un-id"),
    lote("detalle", {"match_id": 99999999999, "detail": {}})])
def test_un_lote_mal_puesto_responde_400_y_no_se_da_por_recibido(interno, s, cuerpo):
    r = interno.post("/interno/carga/lotes", json=cuerpo)
    assert (r.status_code, r.json()["error"]) == (400, "DATO_INVALIDO") and contar(s, m.ReceivedBatch) == 0


# --------------------------------------------------------------------------- lo que guarda cada tipo


def test_resultados_crea_el_partido_con_estadisticas_y_cuotas(interno, s):
    enviar(interno, resultados(fila(referee="M Oliver")))
    mt = s.scalar(select(m.Match))
    assert (mt.home_team.name, mt.home_goals, mt.status, mt.referee.name) == ("Man United", 2, "finished", "M Oliver")
    assert sorted(s.scalars(select(m.TeamMatchStats.shots))) == [9, 11] and contar(s, m.OddsSnapshot) == 2
    enviar(interno, resultados(fila(referee="M Oliver")))  # la descarga del día siguiente, con otro id
    assert contar(s, m.Match) == 1 and contar(s, m.OddsSnapshot) == 2


def test_calendario_reconoce_los_equipos_de_football_data(interno, s):
    enviar(interno, resultados(fila()))
    assert enviar(interno, calendario(partido(), partido(2, PROXIMO, "scheduled", visitante=(30, "Arsenal"))))["rows"] == 2
    assert contar(s, m.Match) == 2 and sorted(s.scalars(select(m.Team.name))) == ["Arsenal", "Chelsea", "Manchester United"]
    assert s.scalar(select(m.Match.bsd_id).where(m.Match.status == "finished")) == 1


def test_cuotas_crea_los_proximos_que_faltan_y_mueve_los_aplazados(interno, s):
    futura = fila(gl=None, gv=None, inicio=PROXIMO, stats={}, odds=[cuota(kind="opening")])
    assert enviar(interno, lote("cuotas", {"rows": [futura, fila(inicio=JUGADO), futura | {"div": "ZZ"}]}))["rows"] == 1
    (mt,) = s.scalars(select(m.Match))  # ni el ya jugado ni el de otra liga
    assert (mt.status, s.scalar(select(m.OddsSnapshot.kind))) == ("scheduled", "live")
    enviar(interno, lote("cuotas", {"rows": [futura | {"kickoff_utc": (PROXIMO + timedelta(hours=3)).isoformat()}]}))
    s.refresh(mt)
    assert mt.kickoff_utc.replace(tzinfo=UTC) == PROXIMO + timedelta(hours=3) and contar(s, m.Match) == 1


def detalle(match_id, jugado=True, **cambio) -> dict:
    d = {"id": 1, "finished": jugado, "cancelled": False, "kickoff_utc": (JUGADO if jugado else PROXIMO).isoformat(), "home_id": 10, "away_id": 20,
         "home_goals": 2 if jugado else None, "away_goals": 1 if jugado else None, "home_goals_ht": None, "away_goals_ht": None, "referee": None,
         "referee_country": None, "lineup_type": "confirmed" if jugado else "predicted",
         "players": [{"id": 100, "name": "Uno", "team_id": 10, "position": "FW", "is_starter": True, "market_value": 1e6, "season_rating": None, "shirt": 9, "x": 0.5, "y": 0.9}],
         "unavailable": [{"id": 150, "name": "Lesionado", "team_id": 10, "kind": "injury", "reason": "Knee", "expected_return": None, "market_value": None, "season_rating": None}],
         "team_stats": {"10": {"shots": 12.0, "xg": 1.4}}, "player_stats": {"100": {"team_id": 10, "name": "Uno", "minutes": 90.0, "goals": 1.0}} if jugado else {},
         "team_info": {"10": {"formation": "4-4-2", "coach": "Ana"}}}
    return lote("detalle", {"match_id": match_id, "stats_only": False, "detail": d} | cambio)


def test_detalle_guarda_alineacion_bajas_y_estadisticas(interno, s):
    enviar(interno, calendario(partido(1), partido(2, PROXIMO, "scheduled")))
    jugado, proximo = s.scalars(select(m.Match).order_by(m.Match.kickoff_utc))
    enviar(interno, detalle(jugado.id))
    previa = detalle(proximo.id, jugado=False)
    previa["contenido"]["detail"]["id"] = 2
    enviar(interno, previa)
    s.expire_all()
    assert (jugado.lineup_status, proximo.lineup_status, jugado.details_fetched_at is not None) == ("confirmed", "predicted", True)
    assert contar(s, m.Lineup) == 2 and s.scalar(select(m.PlayerMatchStats.goals)) == 1
    assert [a.player.name for a in s.scalars(select(m.Availability))] == ["Lesionado"]  # solo del que no se ha jugado
    assert s.scalar(select(m.TeamMatchStats.xg)) == 1.4


def test_detalle_de_una_copa_menor_solo_con_estadisticas(interno, s):
    enviar(interno, calendario(partido(1), liga="UEL"))
    enviar(interno, detalle(s.scalar(select(m.Match.id)), stats_only=True))
    assert contar(s, m.Lineup) == 0 and contar(s, m.Player) == 0 and contar(s, m.TeamMatchStats) == 1


def test_detalle_de_un_partido_fusionado_va_al_que_quedo(interno, s):
    enviar(interno, calendario(partido(1)))
    mt = s.scalar(select(m.Match))
    s.add(m.MergedMatch(viejo_id=777, nuevo_id=mt.id))
    s.commit()
    enviar(interno, detalle(777))
    s.expire_all()
    assert mt.lineup_status == "confirmed"


def test_detalle_de_un_partido_que_ya_no_existe_responde_400(interno, s):
    r = interno.post("/interno/carga/lotes", json=detalle(424242))
    assert r.status_code == 400 and "424242" in r.json()["detalle"]


def test_una_seleccion_nunca_se_confunde_con_un_club(interno, s):
    enviar(interno, calendario(partido(1, local=(1, "Monaco")), liga="L1"))
    enviar(interno, calendario(partido(2, local=(2, "Monaco"), visitante=(3, "Spain")), liga="UNL"))
    assert s.scalar(select(func.count()).select_from(m.Team).where(m.Team.country == store.NATIONAL_TEAM)) == 2


def test_los_ids_son_uuid():
    assert lotes.Lote.model_validate(lote("cuotas", {"rows": []})).id.__class__ is UUID


def test_un_detalle_con_el_numero_de_otro_partido_va_al_suyo(interno, s):
    """Se cargó otra copia en el núcleo mientras el lote esperaba: el mismo número es ahora otro partido."""
    enviar(interno, calendario(partido(5, local=(50, "Arsenal"), visitante=(60, "Everton"), home_goals=0, away_goals=0), partido(1)))
    otro, suyo = (s.scalar(select(m.Match).where(m.Match.bsd_id == b)) for b in (5, 1))
    enviar(interno, detalle(otro.id))
    s.expire_all()
    assert (otro.home_goals, otro.lineup_status, suyo.lineup_status) == (0, None, "confirmed")
    s.delete(suyo)
    s.commit()
    assert interno.post("/interno/carga/lotes", json=detalle(otro.id)).status_code == 400


# --------------------------------------------------------------------------- lo que se entrega tarde


def test_lo_entregado_tarde_vale_desde_que_se_descargo(interno, s):
    """El núcleo estuvo apagado tres días: lo que esperaba no es de hoy."""
    hace = AHORA - timedelta(days=3)
    enviar(interno, calendario(partido(1, PROXIMO, "scheduled")))
    mt = s.scalar(select(m.Match))
    enviar(interno, detalle(mt.id, jugado=False) | {"creado_en": hace.isoformat()})
    s.expunge_all()  # SQLite solo recupera la zona horaria al cargar de nuevo
    enviar(interno, lote("cuotas", {"rows": [fila(gl=None, gv=None, inicio=PROXIMO, stats={}, odds=[cuota(kind="opening")])]}, creado_en=hace))
    s.expunge_all()
    mt = s.scalar(select(m.Match))
    vistos = (mt.details_fetched_at, s.scalar(select(m.Availability.last_seen_at)), s.scalar(select(m.OddsSnapshot.last_seen_at)))
    assert {v.replace(tzinfo=UTC) for v in vistos} == {hace}
    enviar(interno, detalle(mt.id, jugado=False) | {"creado_en": (AHORA + timedelta(days=9)).isoformat()})  # un reloj adelantado
    s.expire_all()
    assert mt.details_fetched_at.replace(tzinfo=UTC) < AHORA + timedelta(hours=1)
