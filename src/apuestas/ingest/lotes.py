"""Guardar lo que llega de ms-carga-datos.

Cada descarga viaja en un lote (`Lote`). El núcleo reconoce los equipos, evita repetir partidos y lo guarda todo en una sola
transacción, junto con el id del lote: si llega dos veces, la segunda no hace nada; si algo falla, no queda nada a medias.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from apuestas.core import names
from apuestas.core.competitions import COMPETITIONS, FULL, season_start_year
from apuestas.db import models as m
from apuestas.ingest import store
from apuestas.ingest.datos import FDRow, FMDetails, FMMatch
from apuestas.ingest.dedupe import current_match


class Lote(BaseModel):
    id: UUID
    tipo: Literal["calendario", "resultados", "cuotas", "detalle"]
    contenido: dict[str, Any]
    creado_en: AwareDatetime | None = None  # cuándo se descargó: pudo esperar días a que el núcleo volviera


class Calendario(BaseModel):
    competition: str
    seasons: dict[int, list[FMMatch]]


class Resultados(BaseModel):
    competition: str
    seasons: dict[int, list[FDRow]]


class Cuotas(BaseModel):
    rows: list[FDRow]


class Detalle(BaseModel):
    match_id: int = Field(ge=1, le=2_147_483_647)
    stats_only: bool = False
    detail: FMDetails


def aplicar(s: Session, lote: Lote) -> int | None:
    """Filas guardadas, o None si ese lote ya se había recibido."""
    try:
        with s.begin_nested():
            s.add(m.ReceivedBatch(id=lote.id, tipo=lote.tipo))
    except IntegrityError:
        return None
    ahora = datetime.now(UTC)
    return _GUARDAR[lote.tipo](s, lote.contenido, min(lote.creado_en or ahora, ahora))


def _competicion(s: Session, code: str) -> m.Competition:
    if code not in COMPETITIONS:
        raise ValueError(f"Competición desconocida: {code}")
    return store.ensure_competitions(s)[code]


# --------------------------------------------------------------------------- calendario (BSD)


def conocer_equipos(s: Session, code: str, partidos: Iterable[FMMatch], source: str) -> None:
    store.learn_teams(s, _competicion(s, code), partidos, source)


def guardar_calendario(s: Session, code: str, temporadas: dict[int, list[FMMatch]], source: str = "bsd") -> int:
    comp = _competicion(s, code)
    for year, partidos in temporadas.items():
        season = store.get_season(s, comp, year)
        for fm in partidos:
            if COMPETITIONS[code].national:  # «Turkey» y «Türkiye» son la misma
                fm.home_name, fm.away_name = names.national(fm.home_name), names.national(fm.away_name)
            store.upsert_match(s, comp, season, fm, source)
    return sum(map(len, temporadas.values()))


def _calendario(s: Session, contenido: dict, _bajado: datetime) -> int:
    c = Calendario.model_validate(contenido)
    _competicion(s, c.competition)
    if not COMPETITIONS[c.competition].national:
        # Con todas las temporadas antes de guardar ninguna: un club puede salir antes en una eliminatoria que en la liga
        conocer_equipos(s, c.competition, [fm for fms in c.seasons.values() for fm in fms], "bsd")
    return guardar_calendario(s, c.competition, c.seasons)


# --------------------------------------------------------------------------- resultados y cuotas (football-data)


def _create_fd_match(s, comp, season, country: str, r: FDRow) -> m.Match:
    home = store.resolve_team(s, "fdco", f"{country}:{r.home}", r.home, country)
    away = store.resolve_team(s, "fdco", f"{country}:{r.away}", r.away, country)
    return store.create_light_match(s, comp, season, r.kickoff_utc, home, away, r.home_goals, r.away_goals)


def _apply_fd_row(s, comp, season, tier: str, country: str, r: FDRow) -> m.Match:
    # En las ligas completas BSD pudo traer antes el partido: se busca por fecha y nombres parecidos antes de crear otro.
    # Así "Verona" (football-data) no duplica a "Hellas Verona"
    match = store.find_match(s, comp.id, r.kickoff_utc, r.home, r.away) if tier == "full" else None
    if match is not None:
        store.learn_team_alias(s, match.home_team_id, "fdco", f"{country}:{r.home}", r.home)
        store.learn_team_alias(s, match.away_team_id, "fdco", f"{country}:{r.away}", r.away)
    else:
        match = _create_fd_match(s, comp, season, country, r)
    if r.home_goals is not None and match.home_goals is None:
        match.home_goals, match.away_goals, match.status = r.home_goals, r.away_goals, "finished"
        match.home_goals_ht, match.away_goals_ht = r.home_goals_ht, r.away_goals_ht
    if r.referee and match.referee_id is None:
        match.referee_id = store.resolve_referee(s, r.referee, source="fdco").id
    if r.stats.get("home") or r.stats.get("away"):
        store.set_observations(s, match, match.home_team_id, "fdco", r.stats.get("home", {}))
        store.set_observations(s, match, match.away_team_id, "fdco", r.stats.get("away", {}))
        store.reconcile(s, match)
    if r.odds:
        store.store_odds(s, match, r.odds, "fdco", captured_at=match.kickoff_utc)
    return match


def guardar_resultados(s: Session, code: str, temporadas: dict[int, list[FDRow]]) -> int:
    comp, cdef = _competicion(s, code), COMPETITIONS[code]
    for year, filas in temporadas.items():
        season = store.get_season(s, comp, year)
        for r in filas:
            _apply_fd_row(s, comp, season, cdef.tier, cdef.country, r)
    return sum(map(len, temporadas.values()))


def _resultados(s: Session, contenido: dict, _bajado: datetime) -> int:
    r = Resultados.model_validate(contenido)
    return guardar_resultados(s, r.competition, r.seasons)


def guardar_cuotas(s: Session, filas: list[FDRow], bajado: datetime) -> int:
    """Próximos partidos con sus cuotas. Los que no existen se crean."""
    por_division = {c.fd_code: c for c in FULL if c.fd_code}
    comps = store.ensure_competitions(s)
    n = 0
    for r in filas:
        cdef = por_division.get(r.div)
        if cdef is None:
            continue
        comp = comps[cdef.code]
        match = store.find_match(s, comp.id, r.kickoff_utc, r.home, r.away)
        if match is None:
            if r.kickoff_utc <= datetime.now(UTC):  # el archivo conserva partidos ya jugados
                continue
            season = store.get_season(s, comp, season_start_year(r.kickoff_utc.date()))
            match = _create_fd_match(s, comp, season, cdef.country, r)
        elif match.fotmob_id is None and match.status == "scheduled":
            match.kickoff_utc = r.kickoff_utc  # cambio de hora
        if r.referee and match.referee_id is None:
            match.referee_id = store.resolve_referee(s, r.referee, source="fdco").id
        vigentes = [o for o in r.odds if o.kind == "opening"]
        for o in vigentes:
            o.kind = "live"
        n += store.store_odds(s, match, vigentes, "fdco_fixtures", bajado)
    return n


# --------------------------------------------------------------------------- detalle de un partido (BSD)


def _detalle(s: Session, contenido: dict, bajado: datetime) -> int:
    d = Detalle.model_validate(contenido)
    match = current_match(s, d.match_id)
    if match is None or match.bsd_id != d.detail.id:
        # Si se cargó otra copia mientras el lote esperaba, ese número puede ser ya de otro partido. El de BSD no cambia
        match = s.scalar(select(m.Match).where(m.Match.bsd_id == d.detail.id))
    if match is None:
        raise ValueError(f"No existe el partido {d.match_id}")
    store.apply_details(s, match, d.detail, d.stats_only, "bsd", bajado)
    return 1


_GUARDAR: dict[str, Callable[[Session, dict, datetime], int]] = {
    "calendario": _calendario, "resultados": _resultados, "cuotas": lambda s, c, bajado: guardar_cuotas(s, Cuotas.model_validate(c).rows, bajado),
    "detalle": _detalle}
