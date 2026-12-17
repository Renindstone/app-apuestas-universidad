"""Lo que el núcleo ofrece a ms-apuestas (api/interno_apuestas.py)."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.pool import StaticPool

from apuestas.api import app as api
from apuestas.api import interno_apuestas
from apuestas.betting import settlement
from apuestas.config import get_settings
from apuestas.db import models as m
from apuestas.ingest import dedupe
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


# --------------------------------------------------------------------------- evaluaciones


ORDEN = {"market": "ou_goals", "selection": "over", "odds": 1.9, "line": 2.5, "bookmaker": "betano"}


@pytest.fixture
def evaluador(monkeypatch):
    def evaluar(_s, _bundle, _match, market, *_):
        if market == "player_goal":
            raise ValueError("Jugador sin proyección para este partido")
        return None, apuesta(prob=0.61234, ev=0.16)

    monkeypatch.setattr(interno_apuestas, "load_bundle", lambda: "modelo")
    monkeypatch.setattr(interno_apuestas.analysis, "evaluate_user_odds", evaluar)


def test_evaluar_devuelve_el_partido_y_los_numeros(s, interno, evaluador):
    mt = partido(s)
    r = interno.post("/interno/evaluaciones", json=ORDEN | {"match": str(mt.id)})
    assert r.status_code == 200, r.text
    assert (r.json()["prob"], r.json()["ev"], r.json()["player_id"]) == (0.6123, 0.16, None)
    assert r.json()["partido"] == {"match_id": mt.id, "home": "Arsenal", "away": "Chelsea", "competition": "EPL",
                                   "competition_name": "Premier League", "kickoff_utc": "2026-12-19T20:00:00+00:00",
                                   "status": "scheduled"}


def test_un_jugador_sin_proyeccion_se_evalua_sin_probabilidad(s, interno, evaluador):
    s.add(m.Player(name="Saka"))
    s.flush()
    r = interno.post("/interno/evaluaciones", json=ORDEN | {"match": str(partido(s).id), "market": "player_goal", "selection": "yes", "player": "Saka"}).json()
    assert (r["prob"], r["ev"]) == (None, None) and r["partido"]["home"] == "Arsenal"


def test_evaluar_dice_que_partido_o_jugador_no_encuentra(s, interno, evaluador):
    r = interno.post("/interno/evaluaciones", json=ORDEN | {"match": "999"})
    assert (r.status_code, r.json()["error"]) == (404, "NO_ENCONTRADO") and "999" in r.json()["detalle"]
    r = interno.post("/interno/evaluaciones", json=ORDEN | {"match": str(partido(s).id), "market": "player_shots", "player": "Nadie"})
    assert r.status_code == 404 and "Nadie" in r.json()["detalle"]


def test_evaluar_una_combinada(s, interno, monkeypatch):
    uno, dos = partido(s), partido(s, "Everton", "Fulham")
    monkeypatch.setattr(interno_apuestas, "load_bundle", lambda: "modelo")
    modelo = SimpleNamespace(players={}, outcome=lambda *_: SimpleNamespace(effective_prob=lambda: 0.5),
                             combinable=lambda *_: False)
    monkeypatch.setattr(interno_apuestas.combos.analysis, "analyze", lambda *_: SimpleNamespace(
        model=modelo, stage="confirmed", data_quality={}))
    cuerpo = {"total_odds": 4.4, "blocks": [
        {"match": str(uno.id), "legs": [{"market": "1x2", "selection": "home", "odds": 2.1}]},
        {"match": str(dos.id), "legs": [{"market": "ou_goals", "selection": "over", "line": 2.5}]}]}
    r = interno.post("/interno/evaluaciones/combinada", json=cuerpo)
    assert r.status_code == 200, r.text
    assert (r.json()["prob"], r.json()["ev"]) == (0.25, 0.1)
    assert [(lg["partido"]["home"], lg["market"], lg["line"], lg["odds"], lg["prob"]) for lg in r.json()["legs"]] == [
        ("Arsenal", "1x2", None, 2.1, 0.5), ("Everton", "ou_goals", 2.5, None, 0.5)]
    cuerpo["blocks"][0]["match"] = "999"
    assert interno.post("/interno/evaluaciones/combinada", json=cuerpo).status_code == 404


# --------------------------------------------------------------------------- liquidaciones


def linea(mt, market="1x2", selection="home", line=None) -> dict:
    return {"match_id": getattr(mt, "id", mt), "market": market, "selection": selection, "line": line, "player_id": None}


def fusionar(s, viejo, nuevo) -> int:
    """Une `viejo` a `nuevo` como lo hace la limpieza de equipos repetidos, y devuelve el id que desaparece."""
    gone = viejo.id
    nuevo.bsd_id = nuevo.id  # sobrevive el que tiene id de la fuente
    viejo.bsd_id = None
    assert dedupe._merge_matches(s, nuevo, viejo, viejo.home_team_id, nuevo.home_team_id) is nuevo
    s.flush()
    return gone


def test_una_apuesta_a_un_partido_fusionado_dos_veces_se_liquida(s, interno):
    a, b, c = partido(s), partido(s, "Arsenal FC", "Chelsea FC"), partido(s, "Arsenal.", "Chelsea.", status="finished", home_goals=2, away_goals=1)
    viejo = fusionar(s, a, b)
    intermedio = fusionar(s, b, c)
    r = interno.post("/interno/liquidaciones", json=[linea(viejo), linea(intermedio, selection="away")]).json()
    assert [(x["match_id"], x["result"]) for x in r] == [(c.id, "win"), (c.id, "loss")]


def test_liquidaciones_conserva_el_orden_y_un_fallo_no_frena_a_las_demas(s, interno):
    fin = partido(s, status="finished", home_goals=0, away_goals=1)
    r = interno.post("/interno/liquidaciones", json=[linea(fin), linea(987654), linea(fin, "dc", "raro"), linea(fin, selection="away")]).json()
    assert [(x["result"], bool(x["error"])) for x in r] == [("loss", False), (None, True), (None, True), ("win", False)]


def test_aplazado_o_cancelado_se_anula_y_el_pendiente_espera(s, interno):
    filas = [linea(partido(s, f"Local {e}", f"Visita {e}", status=e)) for e in ("cancelled", "postponed", "scheduled")]
    assert [x["result"] for x in interno.post("/interno/liquidaciones", json=filas).json()] == ["void", "void", None]


def test_liquidaciones_trae_la_cuota_de_cierre(s, interno, monkeypatch):
    fin = partido(s, status="finished", home_goals=2, away_goals=1)
    monkeypatch.setattr(picks, "closing_reference", lambda *_: (1.9, "pinnacle", SABADO))
    (r,) = interno.post("/interno/liquidaciones", json=[linea(fin)]).json()
    assert r["closing"] == {"odds": 1.9, "source": "pinnacle", "at": "2026-12-19T20:00:00+00:00"}


def test_liquidaciones_entre_1_y_200(interno):
    for n in (0, 201):
        assert interno.post("/interno/liquidaciones", json=[linea(1)] * n).status_code == 400


# --------------------------------------------------------------------------- por qué falló


def test_recomendacion_fallida_sin_previa(s, interno, monkeypatch):
    fin = partido(s, status="finished", home_goals=2, away_goals=1)
    monkeypatch.setattr(interno_apuestas.failure.predictions, "usable", lambda *_: ({}, set()))
    monkeypatch.setattr(interno_apuestas.failure.radar, "status", lambda *_: {})
    r = interno.get("/interno/recomendacion-fallida", params={"match_id": fin.id, "creada_en": "2026-12-19T12:00:00+00:00"})
    assert r.json() == {"match": "Arsenal vs Chelsea", "score": "2-1", "has_preview": False, "teams": [], "players": [], "flagged": []}
    assert interno.get("/interno/recomendacion-fallida", params={"match_id": 987654, "creada_en": "2026-12-19T12:00:00+00:00"}).status_code == 404


# --------------------------------------------------------------------------- arreglos de la revisión


def de(home, away, inicio=SABADO) -> dict:
    """Los datos del partido que ms-apuestas guardó al registrar la apuesta."""
    return {"home": home, "away": away, "kickoff_utc": inicio.isoformat()}


def test_si_el_numero_es_ahora_de_otro_partido_no_se_liquida(s, interno):
    """Al cargar otra copia de la base, los partidos nuevos pueden cambiar de número."""
    otro = partido(s, status="finished", home_goals=2, away_goals=1)
    (r,) = interno.post("/interno/liquidaciones", json=[linea(otro) | de("Roma", "Juventus")]).json()
    assert r["result"] is None and r["error"]
    # Comparte un equipo, pero no es el mismo partido
    (r,) = interno.post("/interno/liquidaciones", json=[linea(otro) | de("Arsenal", "Juventus", SABADO - timedelta(days=7))]).json()
    assert r["result"] is None and r["error"]


def test_encuentra_el_partido_aunque_su_numero_haya_cambiado(s, interno):
    otro, suyo = partido(s), partido(s, "Roma", "Juventus", inicio=SABADO + timedelta(days=1), status="finished", home_goals=2, away_goals=1)
    r = interno.post("/interno/liquidaciones", json=[linea(otro) | de("Roma", "Juventus"), linea(987654) | de("Roma", "Juventus")]).json()
    assert [(x["match_id"], x["result"], x["error"]) for x in r] == [(suyo.id, "win", None)] * 2
    assert r[0]["kickoff_utc"] == "2026-12-20T20:00:00+00:00"


@pytest.mark.parametrize("local, visitante, guardado", [
    ("Spain", "Germany", ("España", "Alemania")), ("Arsenal", "Chelsea", ("Arsenal FC", "Chelsea")),
    ("Arsenal", "Chelsea", ("Arsenal", "Un nombre muy distinto"))])  # mismo equipo a la misma hora: es ese
def test_reconoce_el_mismo_partido_con_el_nombre_retocado(s, interno, local, visitante, guardado):
    mt = partido(s, local, visitante, status="finished", home_goals=2, away_goals=1)
    assert interno.post("/interno/liquidaciones", json=[linea(mt) | de(*guardado)]).json()[0]["result"] == "win"


@pytest.mark.parametrize("cambio", [
    {"market": "foo", "selection": "bar"}, {"market": "combo"}, {"market": "btts", "selection": "foo"}, {"market": "dc", "selection": "home"},
    {"market": "1x2", "selection": "over"}, {"market": "ou_goles"}, {"market": "player_goal", "selection": "yes"}, {"market": "eh", "selection": "yes"}])
def test_no_se_registra_lo_que_no_se_puede_liquidar(s, interno, evaluador, cambio):
    ref = {"match": str(partido(s).id)}
    r = interno.post("/interno/evaluaciones", json=ORDEN | ref | cambio)
    assert (r.status_code, r.json()["error"]) == (400, "DATO_INVALIDO")
    pata = {k: (ORDEN | cambio)[k] for k in ("market", "selection", "line")}
    r = interno.post("/interno/evaluaciones/combinada", json={"total_odds": 3, "blocks": [ref | {"legs": [pata, pata]}]})
    assert r.status_code == 400


def test_todo_lo_que_se_acepta_se_puede_liquidar(s):
    fin = partido(s, status="finished", home_goals=2, away_goals=1)
    s.add_all(m.TeamMatchStats(match_id=fin.id, team_id=t, is_home=h, goals=1, shots=9, shots_on_target=4, corners=5, fouls=9, yellow_cards=2,
                               red_cards=0, offsides=1) for t, h in ((fin.home_team_id, True), (fin.away_team_id, False)))
    s.flush()
    for mercado, selecciones in settlement.SELECCIONES.items():
        for seleccion in selecciones:
            assert settlement.settle(s, fin, mercado, seleccion, 0.5, None) is not None or mercado.startswith("player_"), (mercado, seleccion)


def test_la_seleccion_se_guarda_normalizada(s, interno, evaluador):
    r = interno.post("/interno/evaluaciones", json=ORDEN | {"match": str(partido(s).id), "market": "1X2", "selection": "Local", "line": None}).json()
    assert (r["market"], r["selection"]) == ("1x2", "home")


def test_un_dia_imposible_responde_400(interno):
    for dia in ("9999-12-31", "0001-01-01"):
        assert interno.get("/interno/candidatas", params={"dia": dia}).status_code == 400


def test_un_fallo_inesperado_responde_500_con_el_formato_comun(interno, monkeypatch):
    monkeypatch.setattr(picks, "candidates", lambda _d: 1 / 0)
    r = interno.get("/interno/candidatas?dia=2026-12-19")
    assert (r.status_code, r.json()["error"]) == (500, "ERROR_INTERNO") and "division" not in r.text
