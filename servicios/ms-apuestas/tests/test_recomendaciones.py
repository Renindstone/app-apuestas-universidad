"""La apuesta del día: el corte, la elección, lo que se anuncia y lo que cuenta para los aciertos."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest
from app import fechas, recomendaciones
from app.modelos import Recomendacion, Sesion
from conftest import ANA
from sqlalchemy import func, select

DIA = date(2026, 12, 19)
MANANA = datetime(2026, 12, 19, 14, tzinfo=UTC)  # las 09:00 en Lima
INICIO = datetime(2026, 12, 19, 20, tzinfo=UTC)


def partido(id=1, inicio=INICIO) -> dict:
    return {"match_id": id, "competition": "EPL", "competition_name": "Premier League", "kickoff_utc": inicio.isoformat(),
            "kickoff_local": "15:00", "home": f"Local {id}", "away": f"Visita {id}", "home_id": id * 10, "away_id": id * 10 + 1,
            "stage": "pre_lineup", "rivalry": None, "alerts": [{"team": f"Local {id}"}]}


def cuota(match_id=1, **cambio) -> dict:
    """Pasa el corte por defecto (goles, cuota 2,0, 65 %, +10 %, confianza 0,8)."""
    return {"match_id": match_id, "market": "ou_goals", "selection": "over", "line": 2.5, "bookmaker": "bet365", "odds": 2.0,
            "model_prob": 0.64, "sharp_prob": None, "prob": 0.65, "fair_odds": 1.538, "ev": 0.10, "stake_pct": 0.01, "confidence": 0.8,
            "player_id": None, "reasons": ["Motivo"], "label": "Más de 2.5 goles", "eligible": True, "goal_market": True} | cambio


def candidatas(partidos, cuotas, hay_cuotas=True) -> dict:
    return {"date": DIA.isoformat(), "has_odds": hay_cuotas, "matches": partidos, "bets": cuotas,
            "props_to_check": [{"market": "player_goal"}]}


@pytest.fixture
def s():
    with Sesion() as sesion:
        yield sesion


@pytest.fixture
def reloj(monkeypatch):
    class Reloj:
        hora = MANANA

    monkeypatch.setattr(fechas, "ahora", lambda: Reloj.hora)
    return Reloj


def calcular(s, *cuotas, partidos=None, ahora=MANANA, idioma="es", hay_cuotas=True) -> dict:
    partidos = partidos if partidos is not None else [partido(i) for i in sorted({c["match_id"] for c in cuotas})]
    return recomendaciones.calcular(s, DIA, candidatas(partidos, list(cuotas), hay_cuotas), ahora, idioma)


def guardadas(s) -> list[Recomendacion]:
    s.expire_all()
    return list(s.scalars(select(Recomendacion).order_by(Recomendacion.id)))


# --------------------------------------------------------------------------- el corte


@pytest.mark.parametrize("cambio, pasa", [
    ({}, True), ({"prob": 0.60}, True), ({"prob": 0.59}, False), ({"confidence": 0.50}, True), ({"confidence": 0.49}, False),
    ({"ev": 0.03}, True), ({"ev": 0.029}, False), ({"odds": 1.5}, True), ({"odds": 1.49}, False), ({"odds": 2.6}, True),
    ({"odds": 2.61}, False),
    ({"goal_market": False}, False),  # córners y tarjetas: sin validar con cuotas reales
    ({"eligible": False}, False),  # liga a prueba o selecciones
])
def test_que_pasa_el_corte(cambio, pasa):
    assert recomendaciones.pasa_corte(cuota(**cambio)) is pasa


def test_el_informe_conserva_lo_que_espera_el_panel(s):
    r = calcular(s, cuota())
    assert r["date"] == "2026-12-19" and r["props_to_check"] == [{"market": "player_goal"}] and r["notes"] == []
    assert r["matches"][0]["home"] == "Local 1"
    pod, fila = r["pick_of_day"], r["value_bets"][0]
    assert pod == {"pick_id": guardadas(s)[0].id, "match_id": 1, "match": "Local 1 vs Visita 1", "home_id": 10, "away_id": 11,
                   "competition": "Premier League", "kickoff_local": "2026-12-19 15:00", "market": "ou_goals", "selection": "over",
                   "line": 2.5, "bookmaker": "bet365", "odds": 2.0, "prob": 0.65, "fair_odds": 1.54, "ev": 0.1, "confidence": 0.8,
                   "stake_pct": 0.01, "stage": "pre_lineup", "reasons": ["Motivo"], "alerts": [{"team": "Local 1"}]}
    assert (fila["match"], fila["qualifies"], fila["label"], fila["alerts"]) == (
        "Local 1 vs Visita 1", True, "Más de 2.5 goles", [{"team": "Local 1"}])


def test_con_valor_no_lista_empezados_ni_cuotas_bajas_ni_poco_probables(s):
    r = calcular(s, cuota(1), cuota(2), cuota(2, selection="a", odds=1.19, prob=0.95), cuota(2, selection="b", prob=0.59),
                 cuota(2, selection="c", ev=0.3, confidence=0.4), partidos=[partido(1, MANANA - timedelta(minutes=1)), partido(2)])
    # Primero las que pasan el corte; el resto, por valor
    assert [(v["match_id"], v["selection"], v["qualifies"]) for v in r["value_bets"]] == [(2, "over", True), (2, "c", False)]


# --------------------------------------------------------------------------- la elección


def test_elige_la_de_mas_valor_por_confianza_no_la_mas_probable(s):
    r = calcular(s, cuota(1, prob=0.80, ev=0.05), cuota(2, prob=0.61, ev=0.12, confidence=0.7), cuota(3, ev=0.15, confidence=0.5))
    assert r["pick_of_day"]["match_id"] == 2  # 0,084 gana a 0,075 y a 0,040


def test_una_liga_a_prueba_o_un_mercado_de_corners_no_se_elige(s):
    r = calcular(s, cuota(1, eligible=False, ev=0.5), cuota(2, market="ou_corners", goal_market=False, ev=0.5))
    assert r["pick_of_day"] is None and len(r["value_bets"]) == 2
    assert r["notes"] == [recomendaciones.AVISOS["sin_apuesta"]["es"]]


def test_sin_cuotas_lo_dice_en_vez_de_hablar_de_umbrales(s):
    assert calcular(s, partidos=[partido()], hay_cuotas=False)["notes"] == [recomendaciones.AVISOS["sin_cuotas"]["es"]]
    assert calcular(s, partidos=[], hay_cuotas=False)["notes"] == [recomendaciones.AVISOS["sin_apuesta"]["es"]]
    assert calcular(s, partidos=[], idioma="en")["notes"][0].startswith("No bet of the day today: ")


def test_con_el_partido_empezado_ya_no_cambia(s):
    primera = calcular(s, cuota(1, ev=0.05))["pick_of_day"]["pick_id"]
    tarde = INICIO + timedelta(minutes=5)
    r = calcular(s, cuota(2, ev=0.5), partidos=[partido(2, tarde + timedelta(hours=1))], ahora=tarde)  # el 1 ya no está
    assert r["pick_of_day"]["pick_id"] == primera and r["pick_of_day"]["home_id"] == 10


def test_el_recalculo_cambia_la_elegida_y_queda_una_sola(s):
    calcular(s, cuota(1), cuota(2, ev=0.05))
    r = calcular(s, cuota(1, ev=0.04), cuota(2, ev=0.2))
    assert r["pick_of_day"]["match_id"] == 2
    assert [x.partido_id for x in guardadas(s) if x.es_del_dia] == [2]


def test_la_vispera_ensena_una_candidata_pero_no_cuenta_como_la_del_dia(s):
    r = calcular(s, cuota(), ahora=MANANA - timedelta(days=1))
    assert r["pick_of_day"] and [x.cuenta_del_dia for x in guardadas(s)] == [False]


# --------------------------------------------------------------------------- lo anunciado y lo que cuenta


def test_lo_anunciado_no_se_sobrescribe(s):
    calcular(s, cuota())
    calcular(s, cuota(odds=1.8, ev=0.05, prob=0.68))
    (r,) = guardadas(s)
    assert (r.cuota, r.cuota_anunciada, r.valor_anunciado, r.prob_anunciada) == (1.8, 2.0, 0.10, 0.65)


def test_lo_que_no_pasa_el_corte_no_se_anuncia_y_puede_dejar_de_pasarlo(s):
    calcular(s, cuota(1, confidence=0.4), cuota(2))
    calcular(s, cuota(1, confidence=0.4), cuota(2, confidence=0.4))
    uno, dos = guardadas(s)
    assert uno.anunciada_en is None and dos.anunciada_en is not None and dos.pasa_corte is False


def test_si_pierde_el_valor_se_retira_pero_cuenta_para_los_aciertos(s):
    calcular(s, cuota())
    r = calcular(s, partidos=[partido()])
    assert r["pick_of_day"] is None and recomendaciones.AVISOS["retirada"]["es"] in r["notes"]
    assert "Para los aciertos cuenta «Más de 2.5 goles» en Local 1 vs Visita 1" in r["notes"][-1]
    (g,) = guardadas(s)
    assert (g.estado, g.es_del_dia, g.cuenta_del_dia) == ("withdrawn", False, True)
    assert recomendaciones.contador(s)["pending"] == 1


def test_una_retirada_que_vuelve_se_reabre_sin_duplicar(s):
    calcular(s, cuota())
    calcular(s, partidos=[partido()])
    calcular(s, cuota(odds=2.1))
    (g,) = guardadas(s)
    assert (g.estado, g.cuota) == ("open", 2.1)


def test_cuenta_solo_la_mejor_de_las_que_fueron_del_dia(s):
    calcular(s, cuota(1, ev=0.06))  # 0,048 puntos
    calcular(s, cuota(1, ev=0.04), cuota(2, ev=0.10))  # 0,080: pasa a contar esta
    calcular(s, cuota(1, ev=0.05), cuota(2, ev=0.04))  # vuelve a ser la 1, pero con menos puntos: sigue contando la 2
    uno, dos = guardadas(s)
    assert (uno.es_del_dia, uno.cuenta_del_dia, dos.cuenta_del_dia) == (True, False, True)


def test_en_ingles_no_se_guardan_los_motivos_en_ingles(s):
    calcular(s, cuota())
    r = calcular(s, cuota(reasons=["Reason"], label="Over 2.5 goals"), idioma="en")
    assert r["pick_of_day"]["reasons"] == ["Reason"]
    (g,) = guardadas(s)
    assert (g.motivos, g.etiqueta) == (["Motivo"], "Más de 2.5 goles")


# --------------------------------------------------------------------------- por la API


def test_dos_visitas_a_la_vez_eligen_una_sola(api, falsos, reloj, s):
    falsos.respuestas["NUCLEO", "/interno/candidatas"] = candidatas(
        [partido(1), partido(2)], [cuota(1), cuota(2), cuota(2, selection="under")])
    with ThreadPoolExecutor(4) as hilos:
        estados = [r.status_code for r in hilos.map(lambda _: api.get("/del-dia", headers=ANA), range(4))]
    assert estados == [200] * 4
    assert s.scalar(select(func.count()).where(Recomendacion.es_del_dia)) == 1 and len(guardadas(s)) == 3


def test_el_dia_de_hoy_es_el_de_lima_y_pasa_el_idioma(api, falsos, reloj):
    reloj.hora = datetime(2026, 12, 20, 3, tzinfo=UTC)  # las 22:00 del 19
    falsos.respuestas["NUCLEO", "/interno/candidatas"] = candidatas([], [])
    assert api.get("/del-dia", headers=ANA | {"Accept-Language": "en"}).json()["date"] == "2026-12-19"
    assert falsos.pedidas == [("NUCLEO", "GET", "/interno/candidatas", "en", {"params": {"dia": "2026-12-19"}})]


def test_un_dia_pasado_se_ve_con_el_nucleo_apagado(api, falsos, reloj, s):
    calcular(s, cuota(1), cuota(2, confidence=0.4, ev=0.3), cuota(2, selection="x", odds=1.1))
    reloj.hora = MANANA + timedelta(days=1)
    falsos.caidos = {"NUCLEO"}
    r = api.get("/del-dia?dia=2026-12-19", headers=ANA).json()
    assert r["pick_of_day"]["match"] == "Local 1 vs Visita 1" and r["pick_of_day"]["result"] is None
    assert [(v["match"], v["qualifies"], v["is_pick_of_day"]) for v in r["value_bets"]] == [
        ("Local 1 vs Visita 1", True, True), ("Local 2 vs Visita 2", False, False)]


def test_hoy_con_el_nucleo_apagado_responde_503(api, falsos, reloj):
    falsos.caidos = {"NUCLEO"}
    r = api.get("/del-dia", headers=ANA)
    assert (r.status_code, r.json()["error"]) == (503, "SERVICIO_NO_DISPONIBLE")


def test_dia_mal_escrito_responde_400_y_sin_usuario_401(api, falsos):
    assert api.get("/del-dia?dia=ayer", headers=ANA).json()["campo"] == "dia"
    for ruta in ("/del-dia", "/historial", "/contador", "/corte", "/recomendaciones/1/fallo"):
        assert api.get(ruta).status_code == 401


def cerrar(s, resultado, **cambio) -> Recomendacion:
    calcular(s, cuota())
    (r,) = guardadas(s)
    r.estado, r.resultado = "settled", resultado
    for k, v in cambio.items():
        setattr(r, k, v)
    s.commit()
    return r


def test_historial_contador_y_corte(api, falsos, reloj, s):
    r = cerrar(s, "win", clv=0.05, cuota_cierre=1.9, casa_cierre="pinnacle", cierre_en=INICIO - timedelta(minutes=14))
    assert api.get("/contador", headers=ANA).json() == {
        "since": "2026-12-19", "settled": 1, "hits": 1, "misses": 0, "pushes": 0, "pending": 0, "hit_rate": 1.0, "profit_units": 1.0,
        "roi": 1.0, "avg_clv": 0.05, "with_clv": 1}
    h = api.get("/historial?dias=60", headers=ANA).json()
    assert (h["picks"], h["profit_units"], h["hit_rate"], h["last"][0]["pick_id"], h["last"][0]["result"]) == (1, 1.0, 1.0, r.id, "win")
    (p,) = api.get("/corte", headers=ANA).json()["picks"]
    assert p["clv_ref"] == {"book": "pinnacle", "kind": "live", "minutes_before": 14} and p["clv_note"] is None
    assert (p["is_pick_of_day"], p["profit_units"], p["kickoff_local"]) == (True, 1.0, "2026-12-19 15:00")


def test_liquidada_sin_referencia_dice_por_que(api, falsos, reloj, s):
    cerrar(s, "win")
    assert "Pinnacle" in api.get("/corte", headers=ANA).json()["picks"][0]["clv_note"]
    en_ingles = api.get("/corte", headers=ANA | {"Accept-Language": "en"}).json()["picks"][0]
    assert en_ingles["clv_note"].startswith("No reference")


def test_por_que_fallo_solo_de_una_perdida(api, falsos, reloj, s):
    r = cerrar(s, "loss")
    falsos.respuestas["NUCLEO", "/interno/recomendacion-fallida"] = {"match": "Local 1 vs Visita 1", "score": "0-0", "teams": []}
    f = api.get(f"/recomendaciones/{r.id}/fallo", headers=ANA).json()
    assert (f["pick_id"], f["result"], f["score"]) == (r.id, "loss", "0-0")
    r.resultado = "win"
    s.commit()
    for id in (r.id, 999):
        assert api.get(f"/recomendaciones/{id}/fallo", headers=ANA).status_code == 404


def test_los_dias_van_de_1_a_3650(api, falsos):
    for dias in (0, 3651, "x"):
        assert api.get(f"/historial?dias={dias}", headers=ANA).status_code == 400


def test_numeros_y_dias_imposibles_responden_400(api, falsos, reloj):
    assert api.get("/recomendaciones/99999999999999/fallo", headers=ANA).status_code == 400
    for dia in ("9999-12-31", "0001-01-01"):
        assert api.get(f"/del-dia?dia={dia}", headers=ANA).json()["campo"] == "dia"


def test_un_fallo_inesperado_responde_500_con_el_formato_comun(api, falsos, monkeypatch):
    monkeypatch.setattr(recomendaciones, "contador", lambda _s: 1 / 0)
    r = api.get("/contador", headers=ANA)
    assert (r.status_code, r.json()["error"]) == (500, "ERROR_INTERNO") and "division" not in r.text
