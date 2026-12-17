"""El horario del servicio. Las horas son de Lima."""

import logging
import socket
from collections.abc import Callable
from datetime import datetime, time, timedelta
from functools import wraps

from apscheduler.schedulers.background import BackgroundScheduler

from app import candados, descargas, entrega, fechas, sincronizacion
from app.config import LIMA
from app.modelos import Sesion, Tarea

log = logging.getLogger("uvicorn.error")
SITIOS = ("www.football-data.co.uk", "sports.bzzoiro.com")
VOLVER_A_PROBAR = timedelta(minutes=15)
# Minutos antes del partido en que se busca la alineación confirmada, mientras no esté. Suele salir una hora antes
PUNTOS_ALINEACION, CADA_MIN = (70, 50, 35, 20, 10), 5
TRAS_EL_PARTIDO = timedelta(hours=12)
# Las que se recuperan si la PC estaba apagada a su hora, en este orden: hora, minuto y hasta cuándo vale la pena
DIARIAS = {"resultados": (5, 30, timedelta(hours=20)), "previa": (8, 30, timedelta(hours=24))}
POR_REPETIR = {"ocupado": "hay otra descarga en marcha", "nucleo": "el núcleo no responde", "fuentes": "ninguna fuente responde"}
_horario: BackgroundScheduler | None = None


def segura(tarea: Callable[[], None]) -> Callable[[], None]:
    """Un fallo se anota y no para el horario."""
    @wraps(tarea)
    def envuelta() -> None:
        try:
            tarea()
        except Exception:  # noqa: BLE001
            log.exception("Falló la tarea %s", tarea.__name__)
    return envuelta


# --------------------------------------------------------------------------- las diarias


def hay_internet() -> bool:
    """Se resuelve el nombre de alguna fuente. No se les hace ninguna petición."""
    for sitio in SITIOS:
        try:
            socket.getaddrinfo(sitio, 443)
            return True
        except OSError:
            continue
    return False


def volver_a_probar() -> None:
    if _horario:
        _horario.add_job(recuperar, "date", run_date=datetime.now(LIMA) + VOLVER_A_PROBAR, id="recuperar", replace_existing=True)


def _diaria(nombre: str, dias: int, *, resultados: bool, cuotas: bool) -> bool:
    """Si no hay internet, ninguna fuente responde o el núcleo está apagado, no se da por hecha: se repite en 15 minutos."""
    if not hay_internet():
        log.warning("Tarea %s: sin internet; se vuelve a probar en 15 minutos", nombre)
        volver_a_probar()
        return False
    fallo = sincronizacion.correr("diaria", sincronizacion.plan(dias, resultados=resultados, cuotas=cuotas))
    if fallo in POR_REPETIR:
        log.warning("Tarea %s: %s; se vuelve a probar en 15 minutos", nombre, POR_REPETIR[fallo])
        volver_a_probar()
        return False
    if fallo is None:
        with Sesion.begin() as s:
            s.merge(Tarea(nombre=nombre, ultimo_exito=fechas.ahora()))
    return fallo is None


@segura
def resultados() -> None:
    _diaria("resultados", 1, resultados=True, cuotas=False)


@segura
def previa() -> None:
    _diaria("previa", 4, resultados=False, cuotas=True)


def ultima_hora(hora: int, minuto: int, ahora: datetime) -> datetime:
    """La última vez que le tocó, hoy o ayer."""
    local = ahora.astimezone(LIMA)
    toca = datetime.combine(local.date(), time(hora, minuto), LIMA)
    return toca if toca <= local else toca - timedelta(days=1)


def pendientes(ahora: datetime) -> list[str]:
    with Sesion() as s:
        hechas = {t.nombre: t.ultimo_exito for t in s.query(Tarea)}
    out = []
    for nombre, (hora, minuto, margen) in DIARIAS.items():
        toca = ultima_hora(hora, minuto, ahora)
        if ahora - toca <= margen and (nombre not in hechas or hechas[nombre] < toca):
            out.append(nombre)
    return out


@segura
def recuperar() -> None:
    """Las que no corrieron porque la PC estaba apagada, sin internet o con el núcleo caído."""
    for nombre in pendientes(fechas.ahora()):
        log.info("Recuperando la tarea %s", nombre)
        {"resultados": resultados, "previa": previa}[nombre]()
        if nombre in pendientes(fechas.ahora()):
            break  # la siguiente depende de esta


# --------------------------------------------------------------------------- las que corren durante el día


def _si_esta_libre(bajar: Callable[[], int]) -> None:
    """Si ya hay otra descarga, se salta esta vuelta: la siguiente llega en unos minutos."""
    with candados.candado(candados.DESCARGA) as mio:
        if mio and bajar():
            entrega.entregar()


def toca_alineacion(minutos: float) -> bool:
    """Una sola vez por cada punto, aunque el partido no empiece en punto."""
    return any(p - CADA_MIN / 2 < minutos <= p + CADA_MIN / 2 for p in PUNTOS_ALINEACION)


def _falta_en_el_nucleo(que: str) -> list[dict]:
    return (sincronizacion.pendientes(1) or {que: []})[que]


def _falta(partido: dict) -> timedelta:
    return datetime.fromisoformat(partido["kickoff_utc"]) - fechas.ahora()


@segura
def alineaciones() -> None:
    tocan = [p for p in _falta_en_el_nucleo("lineups") if toca_alineacion(_falta(p).total_seconds() / 60)]
    if tocan:
        _si_esta_libre(lambda: descargas.detalles(tocan, 0))


@segura
def tras_el_partido() -> None:
    """El resultado poco después de cada partido, sin esperar a mañana: ms-apuestas liquida con él."""
    recientes = [p for p in _falta_en_el_nucleo("played") if -_falta(p) <= TRAS_EL_PARTIDO]
    if recientes:
        _si_esta_libre(lambda: descargas.detalles(recientes, None))


@segura
def cuotas() -> None:
    _si_esta_libre(lambda: descargas.cuotas())


@segura
def entregar() -> None:
    entrega.entregar()


def programar() -> BackgroundScheduler:
    global _horario
    _horario = h = BackgroundScheduler(timezone=LIMA, job_defaults={"coalesce": True, "misfire_grace_time": 3600})
    h.add_job(resultados, "cron", hour=5, minute=30, id="resultados")
    h.add_job(previa, "cron", hour=8, minute=30, id="previa")
    h.add_job(alineaciones, "cron", minute=f"*/{CADA_MIN}", id="alineaciones")
    h.add_job(tras_el_partido, "cron", minute="15,45", id="tras_el_partido")
    h.add_job(cuotas, "cron", hour="*/3", minute=10, id="cuotas")
    h.add_job(entregar, "interval", minutes=1, id="entregar")
    # Al arrancar, en cuanto Eureka haya dicho dónde está el núcleo
    h.add_job(recuperar, "date", run_date=datetime.now(LIMA) + timedelta(seconds=30), id="recuperar")
    return h
