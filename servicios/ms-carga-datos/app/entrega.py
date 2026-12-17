"""Manda al núcleo lo descargado, en el orden en que se descargó.

El orden importa: el detalle de un partido necesita que el partido ya exista. Por eso, si el núcleo no contesta, se para ahí y
lo demás espera. Reenviar no repite nada: el núcleo recuerda el id de cada lote.
"""

import logging
from datetime import timedelta

from sqlalchemy import delete, func, select

from app import candados, fechas, servicios
from app.errores import ErrorApi
from app.modelos import Ejecucion, Lote, Sesion

log = logging.getLogger("uvicorn.error")
MAX_INTENTOS = 5  # de un lote con el que el núcleo falla siempre; que esté apagado no cuenta
GUARDAR = timedelta(days=7)
GUARDAR_EJECUCIONES = timedelta(days=90)


def entregar(espera_s: float = 0) -> dict:
    """`espera_s`: cuánto se espera si otro está entregando. Sin esperar, lo pendiente puede ser suyo y no un fallo."""
    hecho = {"entregados": 0, "rechazados": 0}
    with candados.candado(candados.ENTREGA, espera_s) as mio:
        if mio:
            while _siguiente(hecho):
                pass
            _limpiar()
    with Sesion() as s:
        pendientes = s.scalar(select(func.count()).where(Lote.estado == "pendiente"))
    return hecho | {"pendientes": pendientes}


def _siguiente(hecho: dict) -> bool:
    """Entrega el primero de la cola. False si no queda ninguno o hay que esperar."""
    with Sesion() as s:
        lote = s.scalar(select(Lote).where(Lote.estado == "pendiente").order_by(Lote.orden).limit(1))
        s.commit()  # no se espera a la red con una transacción abierta
        if lote is None:
            return False
        seguir = True
        try:
            servicios.llamar(servicios.NUCLEO, "POST", "/interno/carga/lotes",
                             json={"id": str(lote.id), "tipo": lote.tipo, "contenido": lote.contenido, "creado_en": lote.creado_en.isoformat()})
            lote.estado, lote.entregado_en, lote.error = "entregado", fechas.ahora(), None
            hecho["entregados"] += 1
        except ErrorApi as e:
            lote.error = e.detalle
            lote.intentos += 1
            if e.estado == 400 or (e.estado == 502 and lote.intentos >= MAX_INTENTOS):
                lote.estado = "error"
                hecho["rechazados"] += 1
                log.warning("El núcleo rechazó el lote %s (%s): %s", lote.id, lote.tipo, e.detalle)
            else:
                seguir = False
        s.commit()
        return seguir


def _limpiar() -> None:
    ahora = fechas.ahora()
    with Sesion.begin() as s:
        s.execute(delete(Lote).where(Lote.estado == "entregado", Lote.entregado_en < ahora - GUARDAR))
        s.execute(delete(Ejecucion).where(Ejecucion.inicio < ahora - GUARDAR_EJECUCIONES))
