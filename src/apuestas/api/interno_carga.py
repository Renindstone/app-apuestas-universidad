"""Lo que ms-carga-datos le pide al núcleo: guardar lo descargado, qué falta por bajar y entrenar. El gateway no deja pasar
`/interno`. Contrato en servicios/ms-carga-datos/README.md.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from apuestas.archive import seasons
from apuestas.config import get_settings
from apuestas.core.competitions import COMPETITIONS, season_start_year
from apuestas.db import models as m
from apuestas.db.session import session_scope
from apuestas.ingest import dedupe, lotes, store
from apuestas.models import fitting
from apuestas.services import queries

log = logging.getLogger(__name__)
rutas = APIRouter(prefix="/interno/carga")


@rutas.post("/lotes")
def recibir(lote: lotes.Lote) -> dict:
    """Guarda un lote entero o nada. Repetirlo no hace daño."""
    try:
        with session_scope() as s:
            filas = lotes.aplicar(s, lote)
    except ValidationError as exc:
        fallo = exc.errors()[0]
        raise HTTPException(400, f"Lote no válido en {'.'.join(map(str, fallo['loc']))}: {fallo['msg']}") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"rows": filas or 0, "repeated": filas is None}


# --------------------------------------------------------------------------- qué falta por bajar


# De las competiciones completas, todo; de las copas menores, solo lo jugado y sin alineaciones (sus onces rotados cambiarían
# el once típico); de los torneos de selecciones, lo jugado con sus alineaciones
COMPLETAS = [c.code for c in COMPETITIONS.values() if c.tier == "full"]
CON_DETALLE = [*COMPLETAS, *(c.code for c in COMPETITIONS.values() if c.tier == "light" and c.fotmob_stats)]
TERMINADO = timedelta(hours=3)  # desde el inicio
ALINEACIONES = timedelta(minutes=75)


def _pendiente(s: Session, mt: m.Match) -> dict:
    cdef = COMPETITIONS[mt.competition.code]
    sabido = store.played(s, mt, "bsd")
    return {"match_id": mt.id, "bsd_id": mt.bsd_id, "kickoff_utc": mt.kickoff_utc.isoformat(),
            "stats_only": cdef.tier != "full" and not cdef.national, "known": sabido and asdict(sabido)}


def hay_partidos(s: Session) -> bool:
    return s.scalar(select(m.Match.id).where(m.Match.status == "finished").limit(1)) is not None


@rutas.get("/pendientes")
def pendientes(dias: Annotated[int, Query(ge=1, le=14)] = 4, limite: Annotated[int, Query(ge=0, le=200)] = 40) -> dict:
    """Temporadas sin resultados y partidos que necesitan su detalle."""
    ahora = datetime.now(UTC)
    actual = season_start_year(ahora.date())
    with session_scope() as s:
        def buscar(ligas: list[str], *donde, orden=m.Match.kickoff_utc, tope: int | None = None) -> list[dict]:
            return [_pendiente(s, mt) for mt in s.scalars(
                select(m.Match).join(m.Competition, m.Competition.id == m.Match.competition_id)
                .where(m.Competition.code.in_(ligas), m.Match.bsd_id.is_not(None), *donde).order_by(orden).limit(tope))]

        por_jugar = (m.Match.status == "scheduled", m.Match.kickoff_utc >= ahora - TERMINADO)
        # Con que falte una liga se pide todo: la primera carga pudo cortarse a la mitad. Repetirla apenas cuesta, por la caché.
        # A cada fuente, lo que solo trae ella: las copas y las selecciones son de BSD (no todas se juegan cada año)
        anteriores = range(actual - get_settings().history_seasons, actual)
        de_fdco = {c.code for c in COMPETITIONS.values() if c.fd_code or c.fd_extra}
        deben = {"fdco": de_fdco, "bsd": {c.code for c in COMPETITIONS.values() if c.code not in de_fdco and (
            c.fotmob_seasons is None or not c.fotmob_seasons.keys().isdisjoint(anteriores))}}
        con_historial = set(s.scalars(select(m.Competition.code).where(select(m.Match.id).join(m.Season).where(
            m.Match.competition_id == m.Competition.id, m.Match.status == "finished", m.Season.start_year < actual).exists())))
        return {
            "seasons": {fuente: [actual] if con_historial >= ligas else [*anteriores, actual] for fuente, ligas in deben.items()},
            "upcoming": buscar(COMPLETAS, *por_jugar, m.Match.kickoff_utc <= ahora + timedelta(days=dias)),
            "played": buscar(CON_DETALLE, m.Match.kickoff_utc < ahora - TERMINADO, m.Match.status.in_(["finished", "scheduled"]),
                             or_(m.Match.details_fetched_at.is_(None), m.Match.details_fetched_at < m.Match.kickoff_utc + m.DETALLE_DEFINITIVO),
                             orden=m.Match.kickoff_utc.desc(), tope=limite),
            "lineups": buscar(COMPLETAS, m.Match.status == "scheduled", m.Match.kickoff_utc >= ahora, m.Match.kickoff_utc <= ahora + ALINEACIONES,
                              or_(m.Match.lineup_status.is_(None), m.Match.lineup_status != "confirmed")),
        }


# --------------------------------------------------------------------------- entrenar


_entrenando = threading.Lock()


def hoy() -> date:
    return datetime.now(get_settings().tz).date()


def _sin_parar(nombre: str, fn) -> dict:
    """Lo que acompaña al entrenamiento: si falla, el modelo nuevo vale igual."""
    try:
        return fn() or {}
    except Exception:  # noqa: BLE001
        log.exception("Falló: %s", nombre)
        return {}


@rutas.post("/entrenamiento")
def entrenar(despues: BackgroundTasks) -> dict:
    """Une los equipos repetidos y entrena. Los lunes, además, guarda aparte las temporadas viejas.

    Los escudos que falten se bajan después de contestar: la primera vez son minutos."""
    if not _entrenando.acquire(blocking=False):
        raise HTTPException(409, "Ya hay un entrenamiento en marcha.")
    try:
        with session_scope() as s:
            if not hay_partidos(s):
                raise HTTPException(400, "Aún no hay partidos con los que entrenar.")
            unidos = dedupe.merge_safe(s)
        modelo = fitting.fit_all()
        fitting.save_bundle(modelo)
        fitting.store_team_ratings(modelo)
        log.info("Modelo actualizado a %s; %d equipos repetidos unidos", modelo.as_of, len(unidos))
        despues.add_task(_sin_parar, "escudos", lambda: {"n": queries.warm_team_logos()})
        guardadas = _sin_parar("temporadas", seasons.apply_tiers) if hoy().weekday() == 0 else {}
        return {"model_as_of": modelo.as_of.isoformat(), "merged_teams": len(unidos), "archived": len(guardadas)}
    finally:
        _entrenando.release()
