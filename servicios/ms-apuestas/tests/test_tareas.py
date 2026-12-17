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
    (NUEVE - timedelta(hours=3), HOY, [NUEVE - timedelta(hours=2)], True),  # un partido de madrugada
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
