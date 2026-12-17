"""El horario: cuándo toca elegir y que un fallo no lo pare."""

from datetime import UTC, date, datetime, timedelta

import pytest
from app import fechas, tareas
from app.errores import ErrorApi

HOY = date(2026, 12, 19)
NUEVE = datetime(2026, 12, 19, 14, tzinfo=UTC)  # en Lima


@pytest.mark.parametrize("ahora, hecho, inicios, toca", [
    (NUEVE - timedelta(minutes=10), None, [], False),  # antes de las 09:00
    (NUEVE, None, [], True),
    (NUEVE, HOY - timedelta(days=1), [], True),
    (NUEVE, HOY, [], False),  # ya se hizo y no hay partidos cerca
    (NUEVE, HOY, [NUEVE + timedelta(minutes=79)], True),
    (NUEVE, HOY, [NUEVE + timedelta(minutes=81)], False),
    (NUEVE, HOY, [NUEVE - timedelta(minutes=1)], False),  # ya empezó
    (NUEVE - timedelta(hours=3), None, [NUEVE - timedelta(hours=2)], True),  # un partido de madrugada no espera a las 09:00
    (NUEVE - timedelta(hours=3), None, [NUEVE], False),
])
def test_vuelve_a_mirar_solo_si_hay_un_partido_cerca(ahora, hecho, inicios, toca):
    assert tareas.toca_elegir(ahora, hecho, inicios) is toca


def test_si_el_nucleo_no_responde_vuelve_a_probar(monkeypatch):
    monkeypatch.setattr(fechas, "ahora", lambda: NUEVE)
    monkeypatch.setattr(tareas, "_hecho", None)
    respuestas = [ErrorApi(503, "SERVICIO_NO_DISPONIBLE", "x"), {"matches": [{"kickoff_utc": (NUEVE + timedelta(hours=5)).isoformat()}]}]
    pedidas = []

    def del_dia(_s, dia, idioma):
        pedidas.append((dia, idioma))
        r = respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(tareas.recomendaciones, "del_dia", del_dia)
    monkeypatch.setattr(tareas, "_dia", fechas.dia_de(NUEVE))
    for _ in range(3):
        tareas.elegir()  # falla, funciona y ya no toca
    assert pedidas == [(None, "es"), (None, "es")]


def test_un_fallo_inesperado_no_para_el_horario(monkeypatch, caplog):
    monkeypatch.setattr(tareas.liquidacion, "liquidar", lambda *_: 1 / 0)
    tareas.liquidar()
    assert "liquidar" in caplog.text


def test_el_horario():
    h = tareas.programar()
    assert {j.id: str(j.trigger) for j in h.get_jobs()} == {
        "elegir": "cron[minute='*/10']", "liquidar": "cron[minute='20,50']", "al_arrancar": h.get_job("al_arrancar").trigger.__str__()}
    assert str(h.timezone) == "America/Lima"


def test_un_dia_entero_con_un_partido_a_las_07_30(monkeypatch):
    """Antes de las 09:00 empieza uno de cada cuatro partidos: hay que conocer el horario desde primera hora."""
    temprano, tarde = NUEVE - timedelta(minutes=90), NUEVE + timedelta(hours=6)
    partidos = {"matches": [{"kickoff_utc": t.isoformat()} for t in (temprano, tarde)]}
    hora, miradas = [NUEVE - timedelta(hours=9)], []
    monkeypatch.setattr(fechas, "ahora", lambda: hora[0])
    for nombre, valor in (("_hecho", None), ("_dia", None), ("_inicios", [])):
        monkeypatch.setattr(tareas, nombre, valor)
    monkeypatch.setattr(tareas.servicios, "llamar", lambda *_a, **_k: partidos)
    monkeypatch.setattr(tareas.recomendaciones, "del_dia", lambda *_: miradas.append(hora[0]) or partidos)
    while hora[0] < NUEVE + timedelta(hours=7):
        tareas.elegir()
        hora[0] += timedelta(minutes=10)
    assert [t for t in miradas if t < temprano] == [temprano - timedelta(minutes=n) for n in range(80, 0, -10)]
    assert NUEVE in miradas and len([t for t in miradas if NUEVE < t < tarde]) == 8 and miradas[-1] < tarde
