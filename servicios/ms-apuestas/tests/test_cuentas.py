"""Ganancia, combinadas, CLV y contador: los mismos números que en el programa principal."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from app import cuentas


@pytest.mark.parametrize("resultado, esperado", [("win", 9.0), ("half_win", 4.5), ("push", 0), ("void", 0), ("half_loss", -5), ("loss", -10)])
def test_ganancia_de_una_apuesta(resultado, esperado):
    assert cuentas.ganancia(resultado, 10, 1.9) == esperado


@pytest.mark.parametrize("mercado, necesita", [("ou_goals", True), ("ou_corners_home", True), ("ah", True), ("eh", True), ("ah_corners", True),
                                               ("1x2", False), ("btts", False), ("dc", False), ("player_shots", False), ("player_goal", False)])
def test_que_mercados_necesitan_linea(mercado, necesita):
    assert cuentas.necesita_linea(mercado) is necesita


def test_una_seleccion_perdida_pierde_la_combinada_aunque_falten_partidos():
    assert cuentas.ganancia_combinada(10, 6.0, [("win", 2.0), ("loss", 1.5), (None, 2.0)]) == ("loss", -10)


def test_la_combinada_espera_a_todas():
    assert cuentas.ganancia_combinada(10, 6.0, [("win", 2.0), (None, 3.0)]) is None


def test_si_aciertan_todas_paga_la_cuota_total():
    assert cuentas.ganancia_combinada(10, 5.5, [("win", 2.0), ("win", 3.0)]) == ("win", pytest.approx(45.0))


def test_una_anulada_se_descuenta_de_la_cuota():
    resultado, ganancia = cuentas.ganancia_combinada(10, 6.0, [("win", 2.0), ("void", 3.0)])
    assert resultado == "win" and ganancia == pytest.approx(10.0)  # 10 × 6 / 3 − 10


def test_medias_y_todas_anuladas():
    assert cuentas.ganancia_combinada(10, 4.0, [("win", 2.0), ("half_win", 2.0)])[1] == pytest.approx(20.0)
    assert cuentas.ganancia_combinada(10, 4.0, [("void", 2.0), ("push", 2.0)]) == ("void", 0.0)
    assert cuentas.ganancia_combinada(10, 3.0, [("half_loss", 3.0)]) == ("half_loss", pytest.approx(-5.0))


def test_clv():
    assert cuentas.clv(2.0, 1.9) == pytest.approx(0.0526)


def fila(resultado=None, cuota=2.0, creada=datetime(2026, 10, 20, 14, tzinfo=UTC), clv=None):
    return SimpleNamespace(resultado=resultado, cuota=cuota, cuota_anunciada=cuota, creada_en=creada, clv=clv)


def test_contador_vacio():
    r = cuentas.contador([])
    assert r["settled"] == r["hits"] == r["pending"] == r["profit_units"] == 0
    assert r["hit_rate"] is None and r["roi"] is None and r["since"] is None and r["avg_clv"] is None


def test_contador_de_aciertos_fallos_devueltas_y_pendientes():
    r = cuentas.contador([fila("win", 2.0, datetime(2026, 10, 20, 3, tzinfo=UTC), 0.04), fila("half_win", 1.9, clv=-0.02),
                          fila("loss", 2.2), fila("push", 1.8), fila()])
    assert (r["settled"], r["hits"], r["misses"], r["pushes"], r["pending"]) == (4, 2, 1, 1, 1)
    assert r["hit_rate"] == 0.667  # la devuelta no cuenta
    assert (r["profit_units"], r["roi"]) == (0.45, 0.1125)  # +1 +0,45 −1 +0, en 4 apuestas
    assert r["since"] == "2026-10-19"  # las 22:00 del 19 en Lima
    assert (r["avg_clv"], r["with_clv"]) == (0.01, 2)  # solo las que tienen referencia
