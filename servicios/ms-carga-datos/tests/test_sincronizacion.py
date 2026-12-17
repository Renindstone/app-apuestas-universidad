"""«Sincronizar»: un solo trabajo a la vez, con su avance, y las rutas que lo enseñan."""

import threading
import time
from datetime import timedelta

import pytest
from app import candados, descargas, entrega, sincronizacion
from app.modelos import Ejecucion, Lote, Sesion, Sincronizacion
from conftest import ADMIN, ANA
from sqlalchemy import select


@pytest.fixture
def pasos(monkeypatch, nucleo, reloj):
    """Las descargas, de mentira: se anota cuáles se piden. `pasos.freno` las detiene hasta que se suelte."""
    class Pasos(list):
        freno = None

    hechos = Pasos()

    def paso(nombre):
        def hacer(*a):
            hechos.append((nombre, *a))
            if hechos.freno:
                hechos.freno.wait(5)
            return 1
        return hacer

    for nombre in ("calendarios", "resultados", "cuotas", "detalles"):
        monkeypatch.setattr(descargas, nombre, paso(nombre))
    nucleo.pendientes |= {"seasons": {"fdco": [2025, 2026], "bsd": [2024, 2026]}, "upcoming": ["proximo"], "played": ["jugado"]}
    return hechos


def esperar(api) -> dict:
    for _ in range(200):
        estado = api.get("/sincronizaciones/actual", headers=ADMIN).json()
        if not estado["running"]:
            return estado
        time.sleep(0.02)
    raise AssertionError("no termina")


def test_sincroniza_todo_en_orden_y_entrena(api, pasos, nucleo):
    r = api.post("/sincronizaciones", headers=ADMIN)
    assert r.status_code == 202 and r.json()["total_steps"] == 6
    final = esperar(api)
    assert (final["error"], final["done_steps"], final["step"]) == (None, 6, None) and final["finished_at"] and final["next_allowed_at"]
    assert list(pasos) == [("calendarios", [2024, 2026]), ("resultados", [2025, 2026]), ("detalles", ["jugado"], None), ("detalles", ["proximo"], 0), ("cuotas",)]
    assert [p[1] for p in nucleo.pedidas if p[0] == "POST"] == ["/interno/carga/entrenamiento"]


def test_dos_personas_pulsan_sincronizar_a_la_vez(api, pasos):
    pasos.freno = threading.Event()
    assert api.post("/sincronizaciones", headers=ADMIN).status_code == 202
    r = api.post("/sincronizaciones", headers=ADMIN)
    assert (r.status_code, r.json()["error"]) == (409, "EN_MARCHA")
    en_marcha = api.get("/sincronizaciones/actual", headers=ADMIN).json()
    assert en_marcha["running"] and en_marcha["step"] == "Calendario y resultados"
    assert api.get("/sincronizaciones/actual", headers=ADMIN | {"Accept-Language": "en"}).json()["step"] == "Fixtures and results"
    pasos.freno.set()
    esperar(api)


def test_hay_que_esperar_10_minutos_entre_una_y_otra(api, pasos, reloj):
    api.post("/sincronizaciones", headers=ADMIN)
    esperar(api)
    r = api.post("/sincronizaciones", headers=ADMIN)
    assert (r.status_code, r.json()["error"]) == (409, "HACE_POCO") and "10 min" in r.json()["detalle"]
    reloj.hora += timedelta(minutes=10)
    assert api.get("/sincronizaciones/actual", headers=ADMIN).json()["next_allowed_at"] is None
    assert api.post("/sincronizaciones", headers=ADMIN).status_code == 202
    esperar(api)


def test_mientras_descarga_una_tarea_no_se_puede(api, pasos):
    with candados.candado(candados.DESCARGA):
        assert api.post("/sincronizaciones", headers=ADMIN).status_code == 409
    assert pasos == []


def test_si_el_nucleo_cae_lo_dice_y_los_lotes_quedan(api, pasos, nucleo, monkeypatch):
    def baja_y_se_cae(*_):
        with Sesion.begin() as s:
            e = Ejecucion(fuente="fdco", tarea="x")
            s.add(e)
            s.flush()
            s.add(Lote(ejecucion_id=e.id, tipo="resultados", contenido={}))
        nucleo.caido = True

    monkeypatch.setattr(descargas, "resultados", baja_y_se_cae)
    api.post("/sincronizaciones", headers=ADMIN)
    final = esperar(api)
    # Sin cifras: la nota sigue a la vista cuando los lotes ya han llegado
    assert "núcleo" in final["error"] and "Repítela" in final["error"] and not any(c.isdigit() for c in final["error"])
    assert final["done_steps"] < final["total_steps"]
    assert "core" in api.get("/sincronizaciones/actual", headers=ADMIN | {"Accept-Language": "en"}).json()["error"]
    nucleo.caido = False
    assert entrega.entregar()["entregados"] == 1
    assert api.post("/sincronizaciones", headers=ADMIN).status_code == 202  # tras un fallo no hay que esperar
    esperar(api)


def guardar_lote(*_) -> int:
    with Sesion.begin() as s:
        e = Ejecucion(fuente="fdco", tarea="x", estado="ok", filas=1)
        s.add(e)
        s.flush()
        s.add(Lote(ejecucion_id=e.id, tipo="resultados", contenido={}))
    return 1


def cuantos(modelo) -> int:
    with Sesion() as s:
        return len(s.scalars(select(modelo)).all())


def test_con_el_nucleo_apagado_se_baja_una_vez_lo_que_no_depende_de_el(api, pasos, nucleo, monkeypatch):
    for nombre in ("calendarios", "resultados", "cuotas"):
        monkeypatch.setattr(descargas, nombre, guardar_lote)
    nucleo.caido = True
    for _ in range(3):  # cada 15 minutos se vuelve a probar, pero los lotes no se amontonan
        assert api.post("/sincronizaciones", headers=ADMIN).status_code == 202
        assert "núcleo" in esperar(api)["error"]
        assert cuantos(Lote) == 3
    nucleo.caido = False
    api.post("/sincronizaciones", headers=ADMIN)
    assert esperar(api)["error"] is None and len(nucleo.recibidos) == 6


def test_si_el_nucleo_despierta_a_mitad_se_le_vuelve_a_preguntar(api, pasos, nucleo, monkeypatch):
    """Arrancan a la vez y el núcleo tarda: «solo la temporada actual» era para salir del paso, no para toda la vuelta."""
    nucleo.caido = True
    monkeypatch.setattr(descargas, "calendarios", lambda anos: pasos.append(("calendarios", anos)) or setattr(nucleo, "caido", False))
    api.post("/sincronizaciones", headers=ADMIN)
    final = esperar(api)
    assert list(pasos)[:2] == [("calendarios", [2026]), ("resultados", [2025, 2026])]
    assert "núcleo" in final["error"]  # faltan calendarios: no se da por hecha


@pytest.mark.parametrize("filas, bien", [(0, False), (39, True)])
def test_si_ninguna_fuente_da_nada_lo_dice_y_se_puede_repetir(api, pasos, monkeypatch, filas, bien):
    def falla(*_):
        with Sesion.begin() as s:
            s.add(Ejecucion(fuente="bsd", tarea="x", estado="error", error="no responde", filas=filas))

    for nombre in ("calendarios", "resultados", "cuotas", "detalles"):
        monkeypatch.setattr(descargas, nombre, falla)
    api.post("/sincronizaciones", headers=ADMIN)
    final = esperar(api)
    assert (final["error"] is None) == bien and (final["next_allowed_at"] is not None) == bien
    if not bien:
        assert "fuente" in final["error"] and final["done_steps"] < final["total_steps"]
        assert "source" in api.get("/sincronizaciones/actual", headers=ADMIN | {"Accept-Language": "en"}).json()["error"]


def test_si_se_reinicia_a_mitad_se_ve_interrumpida_y_se_puede_repetir(api, pasos):
    with Sesion.begin() as s:
        s.add_all([Sincronizacion(origen="manual", total=6, hechos=2, paso="resultados"), Ejecucion(fuente="fdco", tarea="EPL 2026")])
    estado = api.get("/sincronizaciones/actual", headers=ADMIN).json()
    assert (estado["running"], estado["step"]) == (False, None) and "interrumpió" in estado["error"]
    assert api.post("/sincronizaciones", headers=ADMIN).status_code == 202
    assert esperar(api)["error"] is None
    with Sesion() as s:
        assert s.scalar(select(Ejecucion.estado)) == "error"


def test_un_fallo_inesperado_se_ve_sin_detalles_internos(api, pasos, monkeypatch):
    monkeypatch.setattr(descargas, "cuotas", lambda: 1 / 0)
    api.post("/sincronizaciones", headers=ADMIN)
    final = esperar(api)
    assert "Cuotas" in final["error"] and "division" not in final["error"]


def test_un_apostador_no_entra_ni_llamando_al_servicio(api, pasos):
    for metodo, ruta in (("GET", "/estado"), ("GET", "/ejecuciones"), ("POST", "/sincronizaciones"), ("GET", "/sincronizaciones/actual")):
        assert api.request(metodo, ruta).status_code == 401
        r = api.request(metodo, ruta, headers=ANA)
        assert (r.status_code, r.json()["error"]) == (403, "SIN_PERMISO")
    assert pasos == []


# --------------------------------------------------------------------------- estado e historial


def ejecucion(reloj, horas=0, **datos) -> None:
    with Sesion.begin() as s:
        inicio = reloj.hora + timedelta(hours=horas)
        s.add(Ejecucion(**dict(fuente="fdco", tarea="EPL 2026", inicio=inicio, fin=inicio + timedelta(seconds=2), estado="ok", filas=150) | datos))


def test_el_estado_de_cada_fuente(api, reloj, nucleo):
    assert api.get("/estado", headers=ADMIN).json() == {"sources": {}, "lots": {"pending": 0, "failed": 0}, "bsd": {"used": 0, "limit": 1200}}
    ejecucion(reloj, -5)
    ejecucion(reloj, -1, estado="error", error="www.football-data.co.uk no responde; se vuelve a probar en 29 min")
    ejecucion(reloj, -2, fuente="bsd", tarea="calendario EPL 2026", peticiones=4)
    r = api.get("/estado", headers=ADMIN).json()
    assert r["sources"]["fdco"] == {"task": "EPL 2026", "status": "error", "finished_at": "2026-12-16T14:00:02+00:00", "reason": "El sitio no responde",
                                    "last_ok": "2026-12-16T10:00:02+00:00"}
    assert r["sources"]["bsd"]["status"] == "ok" and r["bsd"]["used"] == 4


def test_sin_clave_no_hay_cupo_que_ensenar(api, reloj, monkeypatch):
    monkeypatch.setattr(descargas.ajustes, "bsd_clave", "")
    assert api.get("/estado", headers=ADMIN).json()["bsd"] is None


@pytest.mark.parametrize("error, motivo", [
    ("Sin conexión a internet: no se pudo resolver sports.bzzoiro.com", "Sin conexión a internet en este equipo"),
    ("No se pudo descargar de www.football-data.co.uk: ReadTimeout", "El sitio no responde"), ("sports.bzzoiro.com respondió 403", "sports.bzzoiro.com respondió 403")])
def test_el_motivo_en_una_linea(error, motivo):
    assert sincronizacion.motivo(error) == motivo


def test_las_ejecuciones_van_por_paginas(api, reloj):
    for i in range(45):
        ejecucion(reloj, -i, tarea=f"t{i}")
    r = api.get("/ejecuciones?pagina=3", headers=ADMIN).json()
    assert (r["total"], r["pagina"], r["por_pagina"], [e["task"] for e in r["ejecuciones"]]) == (45, 3, 20, [f"t{i}" for i in range(40, 45)])
    primera = api.get("/ejecuciones", headers=ADMIN).json()["ejecuciones"][0]
    assert primera | {"id": 0} == {"id": 0, "source": "fdco", "task": "t0", "status": "ok", "rows": 150, "requests": 0, "reason": None,
                                   "started_at": "2026-12-16T15:00:00+00:00", "finished_at": "2026-12-16T15:00:02+00:00"}
    assert api.get("/ejecuciones?pagina=0", headers=ADMIN).status_code == 400


def test_justo_al_terminar_se_puede_empezar_otra(api, pasos):
    """Quien acaba tarda unos milisegundos en soltar el candado: no es motivo para decir que no."""
    soltar = threading.Event()

    def acabando():
        with candados.candado(candados.DESCARGA):
            soltar.set()
            threading.Event().wait(0.3)

    hilo = threading.Thread(target=acabando)
    hilo.start()
    assert soltar.wait(5)
    assert api.post("/sincronizaciones", headers=ADMIN).status_code == 202
    hilo.join()
    esperar(api)


def test_terminar_mientras_se_mira_no_parece_una_interrupcion(api, reloj, nucleo, monkeypatch):
    """Entre leer el avance y mirar el candado, la sincronización puede acabar bien."""
    with Sesion.begin() as s:
        s.add(Sincronizacion(origen="manual", total=6, hechos=5, paso="entrenar"))

    def acaba_justo_ahora(_numero):
        with Sesion.begin() as s:
            s.scalar(select(Sincronizacion)).fin = reloj.hora
        return False

    monkeypatch.setattr(candados, "tomado", acaba_justo_ahora)
    estado = api.get("/sincronizaciones/actual", headers=ADMIN).json()
    assert (estado["running"], estado["error"]) == (False, None) and estado["finished_at"]


def test_si_otro_esta_entregando_se_le_espera_y_no_se_culpa_al_nucleo(api, pasos, monkeypatch):
    """La entrega de cada minuto puede tener el turno justo cuando la sincronización termina un paso."""
    entregando, hilos = threading.Event(), []

    def otro():
        with candados.candado(candados.ENTREGA):
            entregando.set()
            threading.Event().wait(0.4)  # en las pruebas, time.sleep no espera

    def baja(*_):
        with Sesion.begin() as s:
            e = Ejecucion(fuente="bsd", tarea="x", estado="ok")
            s.add(e)
            s.flush()
            s.add(Lote(ejecucion_id=e.id, tipo="calendario", contenido={}))
        hilos.append(threading.Thread(target=otro))
        hilos[0].start()
        assert entregando.wait(5)

    monkeypatch.setattr(descargas, "calendarios", baja)
    api.post("/sincronizaciones", headers=ADMIN)
    final = esperar(api)
    hilos[0].join()
    assert (final["error"], final["done_steps"]) == (None, 6)
