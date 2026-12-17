"""API REST (FastAPI). Documentación interactiva en /docs.

Solo atiende al gateway y a los otros servicios: exige la cabecera `X-Clave-Interna` (api/interno.py). No sabe de
usuarios: todos ven los mismos partidos.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError

from apuestas import __version__
from apuestas.api import i18n, interno, interno_apuestas, interno_carga
from apuestas.services import queries, radar

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with interno.registrado():
        yield


app = FastAPI(title="Apuestas fútbol", version=__version__, lifespan=lifespan,
              description="Análisis de apuestas: Premier League, Bundesliga, LaLiga, Serie A, Ligue 1, Primeira Liga, "
                          "Pro League (Bélgica), Süper Lig (Turquía), Eredivisie, Champions League y UEFA Nations League")

@app.middleware("http")
async def english(request: Request, call_next):
    """Con `Accept-Language: en` (el panel en inglés) los textos de las respuestas JSON salen traducidos, y con `es`
    (el panel en español) las selecciones salen con su nombre en español (api/i18n.py)."""
    response = await call_next(request)
    response.headers.append("Vary", "Accept-Language")
    accept = (request.headers.get("accept-language") or "").strip().lower()
    english = i18n.wants_english(accept)
    if not (english or accept.startswith("es")) or response.headers.get("content-type") != "application/json":
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    data = (i18n.translate if english else i18n.spanish)(json.loads(body))
    headers = {k: v for k, v in response.headers.items() if k != "content-length"}
    return Response(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), response.status_code,
                    headers=headers, media_type="application/json")


app.middleware("http")(interno.solo_gateway)
app.include_router(interno_apuestas.rutas)
app.include_router(interno_carga.rutas)


@app.exception_handler(HTTPException)
async def errores(_: Request, exc: HTTPException) -> Response:
    codigo = {400: "DATO_INVALIDO", 401: "NO_AUTORIZADO", 403: "SIN_PERMISO", 404: "NO_ENCONTRADO", 409: "CONFLICTO"}
    return interno.error(exc.status_code, codigo.get(exc.status_code, "ERROR"), str(exc.detail))


@app.exception_handler(RequestValidationError)
async def dato_invalido(_: Request, exc: RequestValidationError) -> Response:
    campos = ", ".join(str(e["loc"][-1]) for e in exc.errors())
    return interno.error(400, "DATO_INVALIDO", f"Revisa estos datos: {campos}.")


@app.exception_handler(OperationalError)
async def sin_base(request: Request, exc: OperationalError) -> Response:
    """La base está apagada o arrancando: es pasajero, y ms-carga-datos guarda sus lotes y los repite."""
    log.error("Sin base de datos en %s %s: %s", request.method, request.url.path, exc.orig)
    return interno.error(503, "SERVICIO_NO_DISPONIBLE", "La base de datos no está disponible ahora. Vuelve a probar en un momento.")


def _wrap(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except queries.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, "Modelos no entrenados todavía (apuestas train)") from exc


class OddsIn(BaseModel):
    match: str
    market: str
    selection: str
    odds: float
    line: float | None = None
    bookmaker: str = "betano"
    player: str | None = None


class SlipLegIn(BaseModel):
    market: str
    selection: str
    line: float | None = None
    player: str | None = None
    odds: float | None = None


class SlipBlockIn(BaseModel):
    match: str
    odds: float | None = None  # cuota del Bet Builder de este partido, si se conoce
    legs: list[SlipLegIn]


class SlipIn(BaseModel):
    blocks: list[SlipBlockIn]
    total_odds: float | None = None


class AbsenceIn(BaseModel):
    team: str
    player: str
    kind: str = "injury"
    reason: str | None = None
    expected_return: str | None = None


@app.get("/health")
def health() -> dict:
    return {"ok": True, "version": __version__}


@app.get("/status")
def status() -> dict:
    return queries.data_status()


@app.get("/matches")
def matches(days: int = 3, competition: str | None = None) -> list[dict]:
    return queries.upcoming(days, competition)


@app.get("/matches/{ref}/odds")
def match_book_odds(ref: str, bookmaker: str = "betano") -> dict:
    """Cuotas guardadas de una casa (Betano por defecto) para el partido, evaluadas con el modelo."""
    return _wrap(queries.match_book_odds, ref, bookmaker)


@app.get("/teams/{team_id}/logo")
def team_logo(team_id: int) -> Response:
    """Escudo del equipo. Público (sin clave): es una imagen pública y un <img> no puede mandar X-API-Key."""
    try:
        data = queries.team_logo(team_id)
    except (queries.NotFound, FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(404, "Sin escudo") from exc
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "public, max-age=604800"})


@app.get("/matches/{ref}/lineups")
def match_lineups(ref: str) -> dict:
    """Alineaciones probables o confirmadas, con formación y posición en el campo, suplentes y bajas."""
    return _wrap(queries.match_lineups, ref)


@app.get("/matches/{ref}/analysis")
def match_analysis(ref: str) -> dict:
    return _wrap(queries.match_analysis, ref)


@app.get("/compare")
def compare(day: str | None = None, min_edge: float | None = None) -> dict:
    """Cuotas de Betano que pagan más que la justa (sin margen) de Pinnacle, sin modelo."""
    return _wrap(queries.price_comparison, day, min_edge)


@app.get("/week")
def week(day: str | None = None, period: str = "semana") -> dict:
    """Equipo, jugador y once de la semana o del mes (4 semanas): quién sorprendió a la casa (equipos) y a nuestro
    modelo (jugadores)."""
    return _wrap(queries.week_recap, day, True, period)


@app.get("/radar")
def radar_now() -> dict:
    """Equipos en racha y en baja y jugadores en racha de las últimas 4 semanas, con su próximo partido."""
    return _wrap(radar.get)


@app.post("/odds/evaluate")
def evaluate(o: OddsIn) -> dict:
    return _wrap(queries.evaluate_odds, o.match, o.market, o.selection, o.odds, o.line, o.bookmaker, o.player)


@app.get("/teams/{team}/absences")
def absences(team: str) -> dict:
    return _wrap(queries.absences, team)


@app.post("/absences")
def add_absence(a: AbsenceIn) -> dict:
    return _wrap(queries.add_absence, a.team, a.player, a.kind, a.reason, a.expected_return)


@app.get("/referees/{name}")
def referee(name: str) -> dict:
    return _wrap(queries.referee_profile, name)


@app.get("/players/{name}")
def player(name: str, match: str | None = None) -> dict:
    return _wrap(queries.player_projection, name, match)


@app.post("/combos/evaluate")
def evaluate_slip(body: SlipIn) -> dict:
    """Evalúa un cupón: Bet Builders (varias selecciones de un partido) y combinada entre partidos."""
    return _wrap(queries.evaluate_slip, [b.model_dump() for b in body.blocks], body.total_odds)
