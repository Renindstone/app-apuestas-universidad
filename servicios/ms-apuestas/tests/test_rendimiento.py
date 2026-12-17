"""Ganancia, acierto y banca de cada usuario, y los avisos de límite de pérdida."""

from datetime import UTC, datetime, timedelta

import pytest
from app import fechas, mias
from app.modelos import Apuesta, Sesion
from conftest import ANA

JUEVES = datetime(2026, 12, 17, 17, tzinfo=UTC)  # las 12:00 en Lima


@pytest.fixture
def reloj(monkeypatch):
    class Reloj:
        hora = JUEVES

    monkeypatch.setattr(fechas, "ahora", lambda: Reloj.hora)
    return Reloj


def apostar(*filas, usuario_id=1):
    """filas: (ganancia, cuándo) o (ganancia, cuándo, {cambios}); ganancia None es pendiente."""
    with Sesion.begin() as s:
        for ganancia, cuando, *cambio in filas:
            s.add(Apuesta(**dict(
                usuario_id=usuario_id, partido_id=1, local="A", visitante="B", liga="EPL", liga_nombre="Premier League", inicio=cuando,
                casa="betano", mercado="1x2", seleccion="home", cuota=2.0, importe=10.0, ganancia=ganancia, registrada_en=cuando,
                resultado=None if ganancia is None else "win" if ganancia > 0 else "loss") | (cambio[0] if cambio else {})))


def banca(falsos, monto):
    falsos.respuestas["MS-USUARIOS", "/interno/usuarios/1"] = {"id": 1, "activo": True, "banca": monto, "moneda": "PEN"}


def ver(api, ruta="/rendimiento", **cabeceras) -> dict:
    r = api.get(ruta, headers=ANA | cabeceras)
    assert r.status_code == 200, r.text
    return r.json()


def test_la_banca_actual_suma_todo_lo_liquidado(api, falsos, reloj):
    banca(falsos, 500.0)
    viejo = JUEVES - timedelta(days=30)
    apostar((15.0, viejo), (-10.0, viejo), (None, viejo))
    apostar((999.0, viejo), usuario_id=2)
    b = ver(api)["bankroll"]
    assert (b["bankroll"], b["total_profit"], b["current"], b["pending_bets"], b["pending_stake"]) == (500.0, 5.0, 505.0, 1, 10.0)
    assert (b["currency"], b["daily_loss_limit"], b["weekly_loss_limit"], b["warnings"]) == ("PEN", -25.0, -50.0, [])


def test_banca_cero_no_avisa_de_limites(api, falsos, reloj):
    banca(falsos, 0.0)
    assert ver(api)["bankroll"]["warnings"] == []
    apostar((-10.0, JUEVES))
    assert ver(api)["bankroll"]["warnings"] == []  # sin banca no hay límite que calcular


def test_avisa_al_perder_el_5_por_ciento_en_un_dia_de_lima(api, falsos, reloj):
    banca(falsos, 100.0)
    anoche = datetime(2026, 12, 17, 4, 59, tzinfo=UTC)  # las 23:59 del miércoles en Lima
    apostar((-4.0, anoche), (-4.9, JUEVES))
    b = ver(api)["bankroll"]
    assert (b["day_profit"], b["week_profit"], b["warnings"]) == (-4.9, -8.9, [])
    apostar((-0.1, JUEVES))
    assert len(ver(api)["bankroll"]["warnings"]) == 1 and "diario" in ver(api)["bankroll"]["warnings"][0]
    apostar((-1.0, JUEVES - timedelta(days=2)))  # el martes: solo suma a la semana
    assert len(ver(api)["bankroll"]["warnings"]) == 2
    assert "daily" in ver(api, **{"Accept-Language": "en"})["bankroll"]["warnings"][0]


def test_la_semana_empieza_el_lunes(api, falsos, reloj):
    banca(falsos, 100.0)
    lunes = datetime(2026, 12, 14, 5, tzinfo=UTC)  # la medianoche de Lima
    apostar((-20.0, lunes - timedelta(seconds=1)), (-3.0, lunes))
    assert ver(api)["bankroll"]["week_profit"] == -3.0


def test_rendimiento_total_y_por_grupos(api, falsos, reloj):
    banca(falsos, 500.0)
    apostar((10.0, JUEVES, {"clv": 0.04}), (-10.0, JUEVES, {"mercado": "ou_goals", "casa": "bet365", "cuota": 1.5, "liga": "LAL"}),
            (12.0, JUEVES - timedelta(days=40), {"cuota": 4.0}), (None, JUEVES))
    r = ver(api)
    assert r["total"] == {"bets": 3, "staked": 30.0, "profit": 12.0, "roi": 0.4, "hit_rate": 0.667, "avg_odds": 2.5, "avg_clv": 0.04}
    assert {k: sorted(r[k]) for k in ("market", "competition", "bookmaker", "odds_band")} == {
        "market": ["1x2", "ou_goals"], "competition": ["EPL", "LAL"], "bookmaker": ["bet365", "betano"],
        "odds_band": ["1.5-2", "2-2.5", "3.5+"]}
    assert ver(api, "/rendimiento?dias=30")["total"]["bets"] == 2


def test_sin_apuestas_no_hay_porcentajes(api, falsos, reloj):
    banca(falsos, 500.0)
    assert ver(api)["total"] == {"bets": 0, "staked": 0, "profit": 0, "roi": None, "hit_rate": None, "avg_odds": None, "avg_clv": None}


def test_no_se_espera_a_ms_usuarios_con_la_base_ocupada(falsos, reloj):
    """Si ese servicio se cuelga, la conexión a la base no se queda cogida."""
    abierta = []
    with Sesion() as s:
        falsos.respuestas["MS-USUARIOS", "/interno/usuarios/1"] = lambda _d: abierta.append(s.in_transaction()) or {"banca": 100.0, "moneda": "PEN"}
        mias.rendimiento(s, 1, None, "es")
    assert abierta == [False]
