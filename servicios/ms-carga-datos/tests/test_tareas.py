"""El horario: qué toca, qué se recupera y qué pasa sin internet o sin núcleo."""

from datetime import UTC, datetime, timedelta

import pytest
from app import candados, descargas, sincronizacion, tareas
from app.config import LIMA
from app.modelos import Ejecucion, Sesion


def lima(dia, hora, minuto=0) -> datetime:
    return datetime(2026, 12, dia, hora, minuto, tzinfo=LIMA)


@pytest.fixture
def hechas(monkeypatch, nucleo, reloj):
    """Qué se descargó. `hechas.internet`: si hay. `hechas.repetir`: cuántas veces se programó volver a probar."""
    class Hechas(list):
        internet, repetir = True, 0

    h = Hechas()
    monkeypatch.setattr(tareas, "hay_internet", lambda: h.internet)
    monkeypatch.setattr(tareas, "volver_a_probar", lambda: setattr(h, "repetir", h.repetir + 1))
    for nombre in ("calendarios", "resultados", "cuotas", "detalles"):
        monkeypatch.setattr(descargas, nombre, lambda *a, n=nombre: h.append((n, *a)) or 1)
    return h


def test_la_ultima_hora_programada():
    assert tareas.ultima_hora(5, 30, lima(16, 7, 44)) == lima(16, 5, 30)
    assert tareas.ultima_hora(5, 30, lima(16, 4)) == lima(15, 5, 30)


def test_lo_que_no_corrio_con_la_pc_apagada_se_recupera_al_arrancar(hechas, reloj):
    reloj.hora = lima(15, 9)
    tareas.resultados()
    tareas.previa()
    reloj.hora = lima(16, 7, 44)
    assert tareas.pendientes(reloj.hora) == ["resultados"]  # la previa de ayer sí corrió
    reloj.hora = lima(16, 9, 30)
    assert tareas.pendientes(reloj.hora) == ["resultados", "previa"]
    hechas.clear()
    tareas.recuperar()
    assert tareas.pendientes(reloj.hora) == [] and ("cuotas",) in hechas
    reloj.hora = lima(17, 3)
    assert tareas.pendientes(reloj.hora) == []


def test_tras_dias_apagada_la_previa_se_recupera_y_los_resultados_de_hace_mucho_no(hechas, reloj):
    reloj.hora = lima(16, 3)  # las de ayer: resultados, hace 21 h y media; la previa, hace 18 y media
    assert tareas.pendientes(reloj.hora) == ["previa"]


def test_sin_internet_la_tarea_no_se_da_por_hecha(hechas, reloj):
    reloj.hora = lima(16, 7)
    hechas.internet = False
    tareas.resultados()
    assert hechas == [] and tareas.pendientes(reloj.hora)[0] == "resultados" and hechas.repetir == 1
    tareas.recuperar()
    assert hechas == []
    hechas.internet = True
    tareas.recuperar()
    assert tareas.pendientes(reloj.hora) == []


def test_con_el_nucleo_apagado_tampoco_se_da_por_hecha(hechas, reloj, nucleo):
    reloj.hora = lima(16, 7)
    nucleo.caido = True
    tareas.resultados()
    assert tareas.pendientes(reloj.hora)[0] == "resultados" and hechas.repetir == 1


def test_si_las_fuentes_no_responden_tampoco_se_da_por_hecha(hechas, reloj, nucleo, monkeypatch):
    """Hay internet, pero ningún sitio contesta."""
    reloj.hora = lima(16, 7)

    def falla(*_):
        with Sesion.begin() as s:
            s.add(Ejecucion(fuente="fdco", tarea="x", estado="error", error="no responde"))

    for nombre in ("calendarios", "resultados", "detalles"):
        monkeypatch.setattr(descargas, nombre, falla)
    tareas.resultados()
    assert tareas.pendientes(reloj.hora)[0] == "resultados" and hechas.repetir == 1


def test_la_de_resultados_entrena_y_la_previa_no(hechas, nucleo):
    nucleo.pendientes |= {"played": ["jugado"], "upcoming": ["proximo"]}
    tareas.resultados()
    assert hechas == [("calendarios", [2026]), ("resultados", [2026]), ("detalles", ["jugado"], None), ("detalles", ["proximo"], 0)]
    assert ("GET", "/interno/carga/pendientes", {"dias": 1, "limite": 40}) in nucleo.pedidas
    assert "/interno/carga/entrenamiento" in [p[1] for p in nucleo.pedidas]
    nucleo.pedidas.clear()
    tareas.previa()
    assert hechas[-2:] == [("detalles", ["proximo"], 0), ("cuotas",)] and "/interno/carga/entrenamiento" not in [p[1] for p in nucleo.pedidas]


def test_cada_alineacion_se_busca_una_vez_en_cada_punto():
    assert [m for m in range(0, 121, 5) if tareas.toca_alineacion(m)] == [10, 20, 35, 50, 70]
    veces = [m + 2 for m in range(0, 121, 5) if tareas.toca_alineacion(m + 2)]  # un partido a las 14:02
    assert len(veces) == 5


def partido(id, hora) -> dict:
    return {"match_id": id, "kickoff_utc": hora.isoformat()}


def test_solo_se_buscan_las_alineaciones_que_tocan(hechas, nucleo, reloj):
    nucleo.pendientes["lineups"] = [partido(i, reloj.hora + timedelta(minutes=m)) for i, m in ((1, 50), (2, 60), (3, 10))]
    tareas.alineaciones()
    assert [(n, [p["match_id"] for p in ps], c) for n, ps, c in hechas] == [("detalles", [1, 3], 0)]
    nucleo.pendientes["lineups"] = []
    tareas.alineaciones()
    assert len(hechas) == 1


def test_tras_el_partido_solo_lo_de_las_ultimas_12_horas(hechas, nucleo, reloj):
    nucleo.pendientes["played"] = [partido(1, reloj.hora - timedelta(hours=4)), partido(2, reloj.hora - timedelta(hours=13))]
    tareas.tras_el_partido()
    assert [p["match_id"] for p in hechas[0][1]] == [1]


def test_si_ya_hay_una_descarga_la_tarea_se_salta_esa_vuelta(hechas, nucleo, reloj):
    nucleo.pendientes["lineups"] = [partido(1, reloj.hora + timedelta(minutes=50))]
    with candados.candado(candados.DESCARGA):
        tareas.alineaciones()
        tareas.cuotas()
    assert hechas == []


def test_un_fallo_no_para_el_horario(hechas, monkeypatch, caplog):
    monkeypatch.setattr(descargas, "cuotas", lambda: 1 / 0)
    tareas.cuotas()
    assert "cuotas" in caplog.text


def test_el_horario():
    trabajos = {j.id: str(j.trigger) for j in tareas.programar().get_jobs()}
    assert trabajos | {"recuperar": ""} == {
        "resultados": "cron[hour='5', minute='30']", "previa": "cron[hour='8', minute='30']", "alineaciones": "cron[minute='*/5']",
        "tras_el_partido": "cron[minute='15,45']", "cuotas": "cron[hour='*/3', minute='10']", "entregar": "interval[0:01:00]", "recuperar": ""}
    assert sincronizacion.PASOS.keys() >= {"calendario", "entrenar"} and datetime.now(UTC)
