"""El horario del servicio. Las horas son de Lima."""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import wraps

from apscheduler.schedulers.background import BackgroundScheduler

from app import fechas, liquidacion, recomendaciones, servicios
from app.config import LIMA
from app.errores import ErrorApi
from app.modelos import Sesion

log = logging.getLogger("uvicorn.error")
HORA_ELEGIR = 9
CERCA = timedelta(minutes=80)  # las alineaciones salen alrededor de una hora antes
_hecho: date | None = None  # último día en que se eligió
_dia: date | None = None  # de qué día son los de abajo
_inicios: list[datetime] = []  # cuándo empiezan sus partidos


def segura(tarea: Callable[[], None]) -> Callable[[], None]:
    """Un fallo se anota y no para el horario: se vuelve a probar en la siguiente vuelta."""
    @wraps(tarea)
    def envuelta() -> None:
        try:
            tarea()
        except ErrorApi as e:
            log.warning("Tarea %s: %s", tarea.__name__, e.detalle)
        except Exception:  # noqa: BLE001
            log.exception("Falló la tarea %s", tarea.__name__)
    return envuelta


def toca_elegir(ahora: datetime, hecho: date | None, inicios: list[datetime]) -> bool:
    """Una vez al día desde las 09:00, y cada vez que se acerca un partido, también de madrugada: con la alineación cambian
    los números."""
    if any(timedelta() < inicio - ahora <= CERCA for inicio in inicios):
        return True
    return hecho != fechas.dia_de(ahora) and ahora.astimezone(LIMA).hour >= HORA_ELEGIR


def _guardar_inicios(dia: date, informe: dict) -> None:
    global _dia, _inicios
    _dia, _inicios = dia, [datetime.fromisoformat(p["kickoff_utc"]) for p in informe["matches"]]


@segura
def elegir() -> None:
    global _hecho
    ahora = fechas.ahora()
    hoy = fechas.dia_de(ahora)
    if _dia != hoy:  # a primera hora solo se mira el horario: aún no se elige nada
        _guardar_inicios(hoy, servicios.llamar(servicios.NUCLEO, "GET", "/interno/candidatas", params={"dia": hoy.isoformat()}))
    if not toca_elegir(ahora, _hecho, _inicios):
        return
    with Sesion() as s:
        informe = recomendaciones.del_dia(s, None, "es")
    _guardar_inicios(hoy, informe)
    if ahora.astimezone(LIMA).hour >= HORA_ELEGIR:  # la de las 09:00 se hace igual, con las cuotas recién bajadas
        _hecho = hoy
    log.info("Apuesta del día: %s", (informe.get("pick_of_day") or {}).get("match", "no hay"))


@segura
def liquidar() -> None:
    with Sesion() as s:
        hecho = liquidacion.liquidar(s, fechas.ahora())
    if any(hecho.values()):
        log.info("Liquidación: %s", hecho)


def programar() -> BackgroundScheduler:
    horario = BackgroundScheduler(timezone=LIMA, job_defaults={"coalesce": True, "misfire_grace_time": 300})
    horario.add_job(elegir, "cron", minute="*/10", id="elegir")
    # El núcleo actualiza los resultados a y 15, y a y 45
    horario.add_job(liquidar, "cron", minute="20,50", id="liquidar")
    # Al arrancar, en cuanto Eureka haya dicho dónde está el núcleo
    horario.add_job(elegir, "date", run_date=fechas.ahora() + timedelta(seconds=20), id="al_arrancar")
    return horario
