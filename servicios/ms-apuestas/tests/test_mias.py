"""Registrar apuestas y combinadas, y que cada uno vea solo las suyas."""

import pytest
from app.modelos import Apuesta, Sesion
from conftest import ANA, LUIS
from sqlalchemy import func, select

APUESTA = {"match": "7", "market": "ou_goals", "selection": "over", "line": 2.5, "odds": 1.9, "stake": 10, "bookmaker": "betano",
           "player": None, "notes": None}


def partido(id=7, inicio="2026-12-19T20:00:00+00:00") -> dict:
    return {"match_id": id, "home": f"Local {id}", "away": f"Visita {id}", "competition": "EPL", "competition_name": "Premier League",
            "kickoff_utc": inicio, "status": "scheduled"}


COMBINADA = {"total_odds": 6.0, "stake": 5, "bookmaker": "bet365", "blocks": [
    {"match": "7", "odds": None, "legs": [{"market": "1x2", "selection": "home", "line": None, "player": None, "odds": 2.0}]},
    {"match": "8", "odds": 3.0, "legs": [{"market": "ou_goals", "selection": "over", "line": 2.5, "player": None, "odds": None},
                                         {"market": "btts", "selection": "yes", "line": None, "player": None, "odds": None}]}]}


@pytest.fixture
def nucleo(falsos):
    falsos.respuestas["NUCLEO", "/interno/evaluaciones"] = lambda d: {
        "market": d["json"]["market"], "selection": d["json"]["selection"], "partido": partido(int(d["json"]["match"])), "player_id": None, "player": None, "prob": 0.5512, "ev": 0.0473}

    def combinada(d):
        patas, inicio = [], {"7": "2026-12-19T20:00:00+00:00", "8": "2026-12-20T20:00:00+00:00"}
        for b in d["json"]["blocks"]:
            for lg in b["legs"]:
                patas.append({"partido": partido(int(b["match"]), inicio[b["match"]]), "market": lg["market"], "selection": lg["selection"],
                              "line": lg["line"], "player_id": None, "player": None, "odds": lg["odds"], "prob": 0.5,
                              "block_odds": b["odds"] if len(b["legs"]) > 1 else None})
        return {"prob": 0.2, "ev": 0.2, "legs": patas}

    falsos.respuestas["NUCLEO", "/interno/evaluaciones/combinada"] = combinada
    for id in (1, 2):
        falsos.respuestas["MS-USUARIOS", f"/interno/usuarios/{id}"] = {"id": id, "activo": True, "banca": 500.0, "moneda": "PEN"}
    return falsos


def cuantas() -> int:
    with Sesion() as s:
        return s.scalar(select(func.count()).select_from(Apuesta))


def test_registrar_y_ver_una_apuesta(api, nucleo):
    r = api.post("/mias", json=APUESTA, headers=ANA)
    assert r.status_code == 201, r.text
    datos = r.json()
    assert datos | {"bet_id": 0, "bankroll": 0} == {
        "bet_id": 0, "match": "Local 7 vs Visita 7", "market": "ou_goals", "selection": "over", "line": 2.5, "odds": 1.9, "stake": 10.0,
        "model_prob": 0.551, "ev": 0.047, "bankroll": 0}
    assert datos["bankroll"]["pending_bets"] == 1 and datos["bankroll"]["pending_stake"] == 10
    (fila,) = api.get("/mias", headers=ANA).json()
    assert fila == {"bet_id": datos["bet_id"], "match": "Local 7 vs Visita 7", "market": "ou_goals", "selection": "over", "line": 2.5,
                    "odds": 1.9, "stake": 10.0, "bookmaker": "betano", "result": None, "profit": None, "clv": None}


@pytest.mark.parametrize("cambio, campo", [
    ({"odds": 1}, "odds"), ({"odds": 0.5}, "odds"), ({"stake": 0}, "stake"), ({"stake": -5}, "stake"), ({"stake": "mucho"}, "stake"),
    ({"line": None}, "line"), ({"market": "ah", "line": None}, "line"), ({"selection": ""}, "selection"), ({"selection": "x" * 41}, "selection"),
    ({"notes": "x" * 1001}, "notes")])
def test_dice_que_dato_esta_mal(api, nucleo, cambio, campo):
    r = api.post("/mias", json=APUESTA | cambio, headers=ANA)
    assert (r.status_code, r.json()["error"], r.json()["campo"]) == (400, "DATO_INVALIDO", campo)
    assert nucleo.pedidas == [] and cuantas() == 0  # ni se molesta al núcleo


def test_no_entran_infinitos(api, nucleo):
    cabeceras = ANA | {"Content-Type": "application/json"}
    for raro in ("NaN", "Infinity"):
        cuerpo = '{"match": "7", "market": "1x2", "selection": "home", "odds": RARO, "stake": 10}'.replace("RARO", raro)
        assert api.post("/mias", content=cuerpo, headers=cabeceras).status_code == 400


def test_nadie_ve_ni_registra_apuestas_de_otro(api, nucleo):
    assert api.post("/mias", json=APUESTA | {"usuario_id": 2, "user": "luis"}, headers=ANA).status_code == 201  # Ana es la 1
    assert len(api.get("/mias", headers=ANA).json()) == 1 and api.get("/mias", headers=LUIS).json() == []
    assert api.get("/rendimiento", headers=LUIS).json()["bankroll"]["pending_bets"] == 0
    for metodo, ruta in (("GET", "/mias"), ("POST", "/mias"), ("POST", "/mias/combinadas"), ("GET", "/rendimiento")):
        assert api.request(metodo, ruta, json=APUESTA).status_code == 401


def test_partido_que_no_existe_responde_404_y_no_guarda_nada(api, nucleo):
    from app.errores import ErrorApi

    def no_esta(_):
        raise ErrorApi(404, "NO_ENCONTRADO", "No existe el partido 7")

    nucleo.respuestas["NUCLEO", "/interno/evaluaciones"] = no_esta
    r = api.post("/mias", json=APUESTA, headers=ANA)
    assert (r.status_code, r.json()["detalle"], cuantas()) == (404, "No existe el partido 7", 0)


def test_sin_probabilidad_del_modelo_se_registra_igual(api, nucleo):
    nucleo.respuestas["NUCLEO", "/interno/evaluaciones"] = {"market": "player_goal", "selection": "yes", "partido": partido(), "player_id": 9, "player": "Saka", "prob": None, "ev": None}
    r = api.post("/mias", json=APUESTA | {"market": "player_goal", "selection": "yes", "line": None, "player": "saka"}, headers=ANA)
    assert (r.status_code, r.json()["model_prob"], r.json()["ev"]) == (201, None, None)


# --------------------------------------------------------------------------- combinadas


def test_registrar_una_combinada(api, nucleo):
    r = api.post("/mias/combinadas", json=COMBINADA, headers=ANA)
    assert r.status_code == 201, r.text
    assert (r.json()["match"], r.json()["market"], r.json()["selection"], r.json()["model_prob"]) == (
        "Combinada de 3 selecciones", "combo", "3 selecciones", 0.2)
    (fila,) = api.get("/mias", headers=ANA).json()
    assert [(lg["match"], lg["market"], lg["odds"], lg["block_odds"], lg["result"]) for lg in fila["legs"]] == [
        ("Local 7 vs Visita 7", "1x2", 2.0, None, None), ("Local 8 vs Visita 8", "ou_goals", None, 3.0, None),
        ("Local 8 vs Visita 8", "btts", None, 3.0, None)]
    with Sesion() as s:
        assert s.scalar(select(Apuesta)).partido_id == 8  # el que termina último


def con_patas(n) -> dict:
    pata = {"market": "1x2", "selection": "home", "line": None, "player": None, "odds": 2.0}
    return COMBINADA | {"blocks": [{"match": "7", "odds": None, "legs": [pata] * n}]}


@pytest.mark.parametrize("cuerpo", [con_patas(0), con_patas(1), con_patas(21), COMBINADA | {"blocks": []}, COMBINADA | {"total_odds": 1},
                                    COMBINADA | {"stake": 0}])
def test_combinada_mal_puesta_no_entra(api, nucleo, cuerpo):
    r = api.post("/mias/combinadas", json=cuerpo, headers=ANA)
    assert (r.status_code, r.json()["error"]) == (400, "DATO_INVALIDO") and r.json()["detalle"]
    assert nucleo.pedidas == [] and cuantas() == 0


def test_combinada_sin_linea_no_entra(api, nucleo):
    cuerpo = COMBINADA | {"blocks": [{"match": "7", "legs": [{"market": "ou_goals", "selection": "over"}, {"market": "btts", "selection": "yes"}]}]}
    r = api.post("/mias/combinadas", json=cuerpo, headers=ANA)
    assert (r.status_code, r.json()["campo"]) == (400, "line") and nucleo.pedidas == []


# --------------------------------------------------------------------------- con otro servicio apagado


def test_mis_apuestas_se_ven_con_el_nucleo_apagado(api, nucleo):
    api.post("/mias", json=APUESTA, headers=ANA)
    nucleo.caidos = {"NUCLEO"}
    assert len(api.get("/mias", headers=ANA).json()) == 1 and api.get("/rendimiento", headers=ANA).status_code == 200
    assert api.post("/mias", json=APUESTA, headers=ANA).status_code == 503 and cuantas() == 1


def test_se_registra_sin_ms_usuarios_y_la_banca_sale_vacia(api, nucleo):
    nucleo.caidos = {"MS-USUARIOS"}
    r = api.post("/mias", json=APUESTA, headers=ANA)
    assert (r.status_code, r.json()["bankroll"]) == (201, None)
    assert api.get("/rendimiento", headers=ANA).json()["bankroll"] is None


def test_pendientes_y_limite(api, nucleo):
    for _ in range(3):
        api.post("/mias", json=APUESTA, headers=ANA)
    with Sesion.begin() as s:
        s.scalars(select(Apuesta)).first().resultado = "win"
    assert [len(api.get(f"/mias{q}", headers=ANA).json()) for q in ("", "?pendientes=true", "?limite=1")] == [3, 2, 1]


def test_guarda_el_mercado_y_la_seleccion_como_los_entiende_el_nucleo(api, nucleo):
    nucleo.respuestas["NUCLEO", "/interno/evaluaciones"] = {"market": "1x2", "selection": "home", "partido": partido(), "player_id": None,
                                                            "player": None, "prob": 0.5, "ev": 0.05}
    r = api.post("/mias", json=APUESTA | {"market": "1X2", "selection": "Local", "line": None}, headers=ANA)
    assert (r.json()["market"], r.json()["selection"]) == ("1x2", "home")


def test_un_caracter_nulo_responde_400(api, nucleo):
    for campo in ("notes", "match", "bookmaker"):
        r = api.post("/mias", json=APUESTA | {campo: "a\x00b"}, headers=ANA)
        assert (r.status_code, r.json()["campo"]) == (400, campo)
