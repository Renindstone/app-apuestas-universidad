"""Cerrar lo que ya se jugó.

El núcleo dice si cada apuesta ganó, porque tiene los goles, los córners y los jugadores. Aquí se calcula cuánto se ganó.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import cuentas, servicios
from app.modelos import Apuesta, Recomendacion, Seleccion, motor

log = logging.getLogger("uvicorn.error")
LOTE = 200  # lo que el núcleo acepta en una petición
BLOQUEO = 8_000_000
DIAS_CIERRE = 21  # football-data publica las cuotas de cierre días después del partido


def liquidar(s: Session, ahora: datetime) -> dict:
    """Pregunta por todo lo pendiente, en lotes. Cada lote se guarda entero antes del siguiente: si el núcleo se cae a mitad,
    lo hecho queda y el resto se completa en la próxima vuelta."""
    hecho = {"recomendaciones": 0, "apuestas": 0, "clv": 0}
    with motor.connect().execution_options(isolation_level="AUTOCOMMIT") as candado:
        if not candado.scalar(select(func.pg_try_advisory_lock(BLOQUEO))):
            return hecho  # otra copia del servicio ya está en ello
        try:
            filas = _pendientes(s, ahora)
            s.commit()  # no se espera a la red con una transacción abierta
            for i in range(0, len(filas), LOTE):
                _cerrar_lote(s, filas[i:i + LOTE], hecho)
        finally:
            candado.scalar(select(func.pg_advisory_unlock(BLOQUEO)))
    return hecho


def _pendientes(s: Session, ahora: datetime) -> list:
    """Lo que falta por resolver y lo ya resuelto que aún no tiene cuota de cierre. De las apuestas de usuarios se pregunta
    también antes del partido, por si cambia de hora; a las recomendaciones se la actualiza cada cálculo."""
    reciente = ahora - timedelta(days=DIAS_CIERRE)
    simples = s.scalars(select(Apuesta).where(
        Apuesta.mercado != "combo",
        Apuesta.resultado.is_(None) | (Apuesta.cuota_cierre.is_(None) & (Apuesta.inicio >= reciente))).order_by(Apuesta.id))
    combinadas = s.scalars(select(Apuesta).where(Apuesta.mercado == "combo", Apuesta.resultado.is_(None))
                           .options(selectinload(Apuesta.selecciones)).order_by(Apuesta.id))
    anunciada = Recomendacion.anunciada_en.is_not(None)
    recomendaciones = s.scalars(select(Recomendacion).where(
        Recomendacion.inicio <= ahora,
        (Recomendacion.resultado.is_(None) & ((Recomendacion.estado == "open") | anunciada))
        | (Recomendacion.resultado.is_not(None) & Recomendacion.cuota_cierre.is_(None) & anunciada & (Recomendacion.inicio >= reciente))
    ).order_by(Recomendacion.id))
    selecciones = []
    for a in combinadas:
        for x in a.selecciones:
            if x.resultado is None:
                x.apuesta = a  # para volver a ella al saber el resultado
                selecciones.append(x)
    return [*simples, *selecciones, *recomendaciones]


def _cerrar_lote(s: Session, lote: list, hecho: dict) -> None:
    respuestas = servicios.llamar(servicios.NUCLEO, "POST", "/interno/liquidaciones", json=[
        {"match_id": x.partido_id, "market": x.mercado, "selection": x.seleccion, "line": x.linea,
         "player_id": getattr(x, "jugador_id", None), "home": x.local, "away": x.visitante, "kickoff_utc": x.inicio.isoformat()}
        for x in lote])
    for x, r in zip(lote, respuestas, strict=True):
        if r["error"]:
            log.warning("No se pudo liquidar %s %s (%s): %s", type(x).__name__, x.id, x.mercado, r["error"])
            continue
        # El número cambia si el núcleo unió dos partidos repetidos; la hora, si lo movieron
        x.partido_id, x.inicio = r["match_id"], datetime.fromisoformat(r["kickoff_utc"])
        if isinstance(x, Seleccion):
            x.apuesta.inicio = max(otra.inicio for otra in x.apuesta.selecciones)
        if r["result"] is None:
            continue
        if isinstance(x, Seleccion):
            x.resultado = r["result"]
            _cerrar_combinada(x.apuesta, hecho)
        elif x.resultado is None:
            x.resultado = r["result"]
            if isinstance(x, Apuesta):
                x.ganancia = cuentas.ganancia(x.resultado, x.importe, x.cuota)
                hecho["apuestas"] += 1
            else:
                x.estado = "settled" if x.estado == "open" else x.estado
                hecho["recomendaciones"] += 1
            _poner_cierre(x, r["closing"])
        elif _poner_cierre(x, r["closing"]):
            hecho["clv"] += 1
    s.commit()


def _cerrar_combinada(a: Apuesta, hecho: dict) -> None:
    final = cuentas.ganancia_combinada(a.importe, a.cuota, [(x.resultado, x.cuota) for x in a.selecciones])
    if final and a.resultado is None:
        a.resultado, a.ganancia = final
        hecho["apuestas"] += 1


def _poner_cierre(x: Apuesta | Recomendacion, cierre: dict | None) -> bool:
    if cierre is None:
        return False
    x.cuota_cierre = cierre["odds"]
    if isinstance(x, Recomendacion):
        x.casa_cierre, x.cierre_en = cierre["source"], datetime.fromisoformat(cierre["at"])
        x.clv = cuentas.clv(cuentas.cuota_tomada(x), x.cuota_cierre)
    else:
        x.clv = cuentas.clv(x.cuota, x.cuota_cierre)
    return True
