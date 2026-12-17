"""Lo que ms-apuestas le pide al núcleo: cuotas evaluadas, evaluaciones y resultados. El gateway no deja pasar `/interno`.

El núcleo calcula; elegir, guardar y hacer las cuentas es de ms-apuestas. Contrato en servicios/ms-apuestas/README.md.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from apuestas.betting.settlement import settle
from apuestas.db import models as m
from apuestas.db.session import session_scope
from apuestas.ingest.dedupe import current_match
from apuestas.models.fitting import load_bundle
from apuestas.services import analysis, combos, failure, picks, queries

log = logging.getLogger(__name__)
rutas = APIRouter(prefix="/interno")


@contextmanager
def _errores() -> Iterator[None]:
    """Los fallos del núcleo, con el código que esperan los otros servicios."""
    try:
        yield
    except queries.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, "Modelos no entrenados todavía (apuestas train)") from exc


@rutas.get("/candidatas")
def candidatas(dia: date) -> dict:
    """Los partidos del día y todas las cuotas con valor, sin elegir ninguna."""
    with _errores():
        return picks.candidates(dia)


# --------------------------------------------------------------------------- evaluar lo que se quiere registrar


class Orden(BaseModel):
    match: str
    market: str
    selection: str
    odds: float
    line: float | None = None
    bookmaker: str = "betano"
    player: str | None = None


class Pata(BaseModel):
    market: str
    selection: str
    line: float | None = None
    player: str | None = None
    odds: float | None = None


class Bloque(BaseModel):
    match: str
    odds: float | None = None  # cuota del Bet Builder de ese partido, si se conoce
    legs: list[Pata]


class Combinada(BaseModel):
    blocks: list[Bloque]
    total_odds: float


def _partido(mt: m.Match) -> dict:
    """Lo que ms-apuestas copia para enseñar el historial sin preguntar."""
    return {"match_id": mt.id, "home": mt.home_team.name, "away": mt.away_team.name, "competition": mt.competition.code,
            "competition_name": mt.competition.name, "kickoff_utc": mt.kickoff_utc.isoformat(), "status": mt.status}


@rutas.post("/evaluaciones")
def evaluar(o: Orden) -> dict:
    with _errores(), session_scope() as s:
        mt = queries.find_match(s, o.match)
        jugador = combos.find_player(s, o.player, mt) if o.player else None
        try:
            _, ev = analysis.evaluate_user_odds(s, load_bundle(), mt, o.market, o.selection, o.line, o.odds, o.bookmaker,
                                                jugador.id if jugador else None)
            numeros = {"prob": round(ev.prob, 4), "ev": round(ev.ev, 4)}
        except ValueError:  # el modelo no conoce ese mercado: se puede registrar igual
            numeros = {"prob": None, "ev": None}
        return {"partido": _partido(mt), "player_id": jugador.id if jugador else None,
                "player": jugador.name if jugador else None, **numeros}


@rutas.post("/evaluaciones/combinada")
def evaluar_combinada(c: Combinada) -> dict:
    with _errores(), session_scope() as s:
        bloques, partidos = combos.evaluate_blocks(s, load_bundle(), queries._slip_blocks([b.model_dump() for b in c.blocks]))
        sin_partido = [b["partido"] for b in bloques if b["match_id"] is None]
        if sin_partido:
            raise queries.NotFound(f"No se encontró el partido: {', '.join(sin_partido)}")
        sin_jugador = [lg["player"] or "¿?" for b in bloques for lg in b["legs"]
                       if lg["market"].startswith("player_") and lg["player_id"] is None]
        if sin_jugador:
            raise queries.NotFound(f"No se encontró el jugador: {', '.join(sin_jugador)}")
        total = combos.combo_summary(bloques, c.total_odds)
        datos = {mt.id: _partido(mt) for mt in partidos}
        return {"prob": total["prob"], "ev": total["ev"], "legs": [
            {"partido": datos[b["match_id"]], "market": lg["market"], "selection": lg["selection"], "line": lg["line"],
             "player_id": lg["player_id"], "player": lg["player"], "odds": lg["odds"],
             "block_odds": b["odds"] if len(b["legs"]) > 1 else None, "prob": lg["prob"]}
            for b in bloques for lg in b["legs"]]}


# --------------------------------------------------------------------------- resultados


class Pendiente(BaseModel):
    match_id: int
    market: str
    selection: str
    line: float | None = None
    player_id: int | None = None


def _liquidar(s: Session, p: Pendiente) -> dict:
    mt = current_match(s, p.match_id)
    if mt is None:
        return {"match_id": p.match_id, "result": None, "closing": None, "error": "Ese partido no existe."}
    try:
        resultado = settle(s, mt, p.market, p.selection, p.line, p.player_id)
        cierre = picks.closing_reference(s, mt, p.market, p.selection, p.line) if resultado else None
    except Exception as exc:  # noqa: BLE001 - un dato roto no puede frenar a las demás
        log.exception("No se pudo liquidar %s", p)
        return {"match_id": mt.id, "result": None, "closing": None, "error": f"{type(exc).__name__}: {exc}"[:200]}
    return {"match_id": mt.id, "result": resultado, "error": None,
            "closing": cierre and {"odds": cierre[0], "source": cierre[1], "at": cierre[2].isoformat()}}


@rutas.post("/liquidaciones")
def liquidaciones(pendientes: Annotated[list[Pendiente], Body(min_length=1, max_length=200)]) -> list[dict]:
    """Una respuesta por apuesta, en el mismo orden. `match_id` es el actual si el partido era repetido y se unió a otro."""
    with session_scope() as s:
        return [_liquidar(s, p) for p in pendientes]


@rutas.get("/recomendacion-fallida")
def recomendacion_fallida(match_id: int, creada_en: datetime) -> dict:
    with _errores(), session_scope() as s:
        mt = current_match(s, match_id)
        if mt is None:
            raise queries.NotFound("Ese partido ya no existe.")
        return failure.match_report(s, mt, creada_en)
