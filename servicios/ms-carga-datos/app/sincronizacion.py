"""Una descarga completa, paso a paso: la de «Sincronizar» y las dos diarias. Solo corre una a la vez."""

import logging
import queue
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import candados, descargas, entrega, fechas, servicios
from app.config import ajustes
from app.errores import ErrorApi
from app.modelos import Ejecucion, Lote, Sesion, Sincronizacion

log = logging.getLogger("uvicorn.error")
ESPERA = timedelta(minutes=10)  # entre una sincronización manual y otra, para no cargar a las fuentes
ESPERA_ENTREGA_S = 300  # la entrega de cada minuto puede tener el turno: acabará también con lo nuestro
POR_PAGINA = 20
RECIENTES = 40  # partidos jugados sin detalle que se bajan de una vez. El historial entero viene de una copia

PASOS = {
    "calendario": {"es": "Calendario y resultados", "en": "Fixtures and results"},
    "resultados": {"es": "Resultados y cuotas de cierre de football-data", "en": "football-data results and closing odds"},
    "jugados": {"es": "Detalles de los partidos jugados", "en": "Details of the matches played"},
    "proximos": {"es": "Alineaciones, bajas y árbitros de los próximos partidos", "en": "Line-ups, absences and referees of upcoming matches"},
    "cuotas": {"es": "Cuotas de los próximos partidos", "en": "Odds of upcoming matches"},
    "entrenar": {"es": "Reentrenando el modelo", "en": "Retraining the model"},
}
FALLOS = {  # en la base se guarda la clave y, detrás de «:», el dato
    "nucleo": {"es": "El núcleo no respondió y quedó a medias. Lo descargado se entrega solo cuando vuelva. Repítela para terminar.",
               "en": "The core did not respond and it stopped halfway. What was downloaded is delivered on its own when it is back. Run it again to finish."},
    "fuentes": {"es": "Ninguna fuente respondió: no se ha bajado nada nuevo. Repítela en un rato.",
                "en": "No source responded: nothing new was downloaded. Run it again in a while."},
    "interrumpida": {"es": "Se interrumpió al reiniciarse el servicio. Puedes repetirla.", "en": "It was interrupted when the service restarted. You can run it again."},
    "paso": {"es": "Falló en «{x}». El motivo está en el registro del servicio.", "en": "It failed at “{x}”. The reason is in the service log."},
}
Plan = list[tuple[str, Callable[[], object]]]


class NucleoApagado(RuntimeError):
    pass


# --------------------------------------------------------------------------- los pasos


def pendientes(dias: int) -> dict | None:
    """Lo que el núcleo dice que falta, o None si no contesta."""
    try:
        return servicios.llamar(servicios.NUCLEO, "GET", "/interno/carga/pendientes", params={"dias": dias, "limite": RECIENTES})
    except ErrorApi:
        return None


def entregar() -> None:
    if entrega.entregar(ESPERA_ENTREGA_S)["pendientes"]:
        raise NucleoApagado


def entrenar() -> None:
    try:
        servicios.llamar(servicios.NUCLEO, "POST", "/interno/carga/entrenamiento")
    except ErrorApi as e:
        if e.codigo == "SERVICIO_NO_DISPONIBLE":
            raise NucleoApagado from e
        raise


def plan(dias: int, *, resultados: bool, cuotas: bool) -> Plan:
    """Cada paso entrega lo suyo antes del siguiente: lo que falta de un partido depende de que el partido ya esté."""
    temporadas: dict[str, list[int]] = {}  # de cada fuente. Se apuntan una vez: tras el primer paso, el núcleo ya no está vacío

    def paso(bajar: Callable[[dict, dict], object]) -> Callable[[], None]:
        def dar() -> None:
            falta = pendientes(dias)
            if falta and not temporadas:
                temporadas.update(falta["seasons"])
            actual = [fechas.temporada_actual()]
            bajar(falta or {"upcoming": [], "played": []}, temporadas or {"fdco": actual, "bsd": actual})
            entregar()
            if falta is None:  # ha vuelto, pero solo se bajó lo que no dependía de él
                raise NucleoApagado
        return dar

    pasos: Plan = []
    if resultados:
        pasos += [("calendario", paso(lambda _, t: descargas.calendarios(t["bsd"]))), ("resultados", paso(lambda _, t: descargas.resultados(t["fdco"]))),
                  ("jugados", paso(lambda falta, _: descargas.detalles(falta["played"], None)))]
    pasos.append(("proximos", paso(lambda falta, _: descargas.detalles(falta["upcoming"], 0))))
    if cuotas:
        pasos.append(("cuotas", paso(lambda *_: descargas.cuotas())))
    if resultados:
        pasos.append(("entrenar", entrenar))
    return pasos


def _ultima_ejecucion() -> int:
    with Sesion() as s:
        return s.scalar(select(func.max(Ejecucion.id))) or 0


def _nada_bajo(desde: int) -> bool:
    """Se intentó descargar y ninguna fuente dio nada."""
    with Sesion() as s:
        intentos = s.execute(select(Ejecucion.estado, Ejecucion.filas).where(Ejecucion.id > desde)).all()
    return bool(intentos) and not any(estado == "ok" or filas for estado, filas in intentos)


# --------------------------------------------------------------------------- correr


def correr(origen: str, pasos: Plan, aviso: queue.Queue | None = None) -> str | None:
    """Recorre los pasos y devuelve el fallo, si lo hubo. `aviso` recibe si se pudo empezar."""
    # La anterior ya puso su fin, pero puede tardar un instante en soltar el candado
    with candados.candado(candados.DESCARGA, espera_s=1) as mio:
        if not mio:
            if aviso:
                aviso.put(False)
            return "ocupado"
        with Sesion.begin() as s:
            _cerrar_interrumpidas(s)
            esta = Sincronizacion(origen=origen, total=len(pasos), paso=pasos[0][0])
            s.add(esta)
        if aviso:
            aviso.put(True)
        fallo, antes = None, _ultima_ejecucion()
        if entrega.entregar(ESPERA_ENTREGA_S)["pendientes"]:
            fallo, pasos = "nucleo", []  # lo de la vez anterior aún espera: bajarlo otra vez solo amontonaría lotes
        for i, (clave, hacer) in enumerate(pasos):
            _apuntar(esta.id, paso=clave, hechos=i)
            try:
                hacer()
            except NucleoApagado:
                fallo = "nucleo"  # se sigue: lo que no depende del núcleo se baja y espera
            except Exception:  # noqa: BLE001 - se enseña en el panel en vez de dejarla a medias
                log.exception("Sincronización: falló en «%s»", clave)
                fallo = f"paso:{clave}"
                break
        if not fallo and _nada_bajo(antes):
            fallo = "fuentes"
        _apuntar(esta.id, paso=None, fin=fechas.ahora(), error=fallo, **({} if fallo else {"hechos": len(pasos)}))
        return fallo


def _apuntar(id: int, **datos) -> None:
    with Sesion.begin() as s:
        s.execute(update(Sincronizacion).where(Sincronizacion.id == id).values(**datos))


def _cerrar_interrumpidas(s: Session) -> None:
    """Con el candado en la mano no puede haber otra en marcha: lo que quedó abierto es de un reinicio."""
    ahora = fechas.ahora()
    s.execute(update(Sincronizacion).where(Sincronizacion.fin.is_(None)).values(fin=ahora, paso=None, error="interrumpida"))
    s.execute(update(Ejecucion).where(Ejecucion.estado == "en_curso").values(fin=ahora, estado="error", error="Se interrumpió al reiniciarse el servicio"))


def empezar(s: Session, idioma: str) -> dict:
    """La de «Sincronizar»: empieza en segundo plano y contesta enseguida."""
    ultima = s.scalar(select(Sincronizacion).where(Sincronizacion.origen == "manual").order_by(Sincronizacion.id.desc()).limit(1))
    if libre := _puede_desde(ultima):
        raise ErrorApi(409, "HACE_POCO", f"Se sincronizó hace poco: vuelve a intentarlo en {max(1, round((libre - fechas.ahora()).total_seconds() / 60))} min.")
    s.commit()
    aviso: queue.Queue = queue.Queue()
    threading.Thread(target=correr, args=("manual", plan(4, resultados=True, cuotas=True), aviso), name="sincronizar", daemon=True).start()
    if not aviso.get(timeout=10):
        raise ErrorApi(409, "EN_MARCHA", "Ya se están descargando datos. Espera a que termine.")
    return actual(s, idioma)


def _puede_desde(ultima: Sincronizacion | None) -> datetime | None:
    if ultima is None or ultima.fin is None or ultima.error or ultima.fin + ESPERA <= fechas.ahora():
        return None
    return ultima.fin + ESPERA


# --------------------------------------------------------------------------- lo que ve el panel


def _texto(fallo: str | None, idioma: str) -> str | None:
    if not fallo:
        return None
    clave, _, dato = fallo.partition(":")
    return FALLOS[clave][idioma].format(x=PASOS[dato][idioma] if dato in PASOS else dato)


def actual(s: Session, idioma: str) -> dict:
    u = s.scalar(select(Sincronizacion).order_by(Sincronizacion.id.desc()).limit(1))
    if u is None:
        return {"running": False, "started_at": None, "finished_at": None, "step": None, "done_steps": 0, "total_steps": 0, "error": None,
                "next_allowed_at": None}
    en_marcha = u.fin is None and candados.tomado(candados.DESCARGA)
    if u.fin is None and not en_marcha:
        s.refresh(u)  # pudo terminar justo entre las dos miradas: no es una interrupción
    libre = _puede_desde(u) if u.origen == "manual" else None
    return {"running": en_marcha, "started_at": u.inicio, "finished_at": u.fin, "step": PASOS[u.paso][idioma] if en_marcha and u.paso else None,
            "done_steps": u.hechos, "total_steps": u.total,
            "error": _texto(u.error or (None if en_marcha or u.fin else "interrumpida"), idioma), "next_allowed_at": libre}


def motivo(error: str | None) -> str | None:
    """El fallo en una línea que se entienda."""
    if not error:
        return None
    if "Sin conexión a internet" in error:
        return "Sin conexión a internet en este equipo"
    if "no responde" in error or "No se pudo descargar" in error:
        return "El sitio no responde"
    return error[:160]


ESTADOS = {"en_curso": "running", "ok": "ok", "error": "error"}  # como los llama el panel


def estado(s: Session) -> dict:
    fuentes = {}
    for fuente in (descargas.FDCO, descargas.BSD):
        e = s.scalar(select(Ejecucion).where(Ejecucion.fuente == fuente).order_by(Ejecucion.inicio.desc(), Ejecucion.id.desc()).limit(1))
        if e:
            bien = s.scalar(select(func.max(Ejecucion.fin)).where(Ejecucion.fuente == fuente, Ejecucion.estado == "ok"))
            fuentes[fuente] = {"task": e.tarea, "status": ESTADOS[e.estado], "finished_at": _iso(e.fin), "reason": motivo(e.error), "last_ok": _iso(bien)}
    lotes = dict(s.execute(select(Lote.estado, func.count()).group_by(Lote.estado)).all())
    return {"sources": fuentes, "lots": {"pending": lotes.get("pendiente", 0), "failed": lotes.get("error", 0)},
            "bsd": {"used": descargas.gastadas_hoy(), "limit": ajustes.bsd_max_dia} if ajustes.bsd_clave else None}


def _iso(d: datetime | None) -> str | None:
    return d and d.isoformat()


def ejecuciones(s: Session, pagina: int) -> dict:
    filas = s.scalars(select(Ejecucion).order_by(Ejecucion.inicio.desc(), Ejecucion.id.desc()).limit(POR_PAGINA).offset((pagina - 1) * POR_PAGINA))
    return {"total": s.scalar(select(func.count()).select_from(Ejecucion)), "pagina": pagina, "por_pagina": POR_PAGINA, "ejecuciones": [
        {"id": e.id, "source": e.fuente, "task": e.tarea, "status": ESTADOS[e.estado], "rows": e.filas, "requests": e.peticiones,
         "reason": motivo(e.error), "started_at": _iso(e.inicio), "finished_at": _iso(e.fin)} for e in filas]}
