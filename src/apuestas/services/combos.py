"""Combinadas y Bet Builders: la probabilidad de varias selecciones juntas según el modelo."""

from __future__ import annotations

import math

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from apuestas.config import get_settings
from apuestas.db import models as m
from apuestas.services import analysis, queries

_SELECTION_SYNONYMS = {
    "local": "home", "1": "home", "visitante": "away", "visita": "away", "2": "away", "empate": "draw", "x": "draw",
    "mas": "over", "más": "over", "menos": "under", "si": "yes", "sí": "yes",
}


class ComboLeg(BaseModel):
    """Una selección dentro de una combinada o Bet Builder (sin cuota propia)."""

    mercado: str = Field(description="Código del mercado como en evaluar_captura, u 'otro' si no encaja en ninguno")
    seleccion: str = Field(default="", description="home/draw/away, over/under, yes/no o 1x/x2/12")
    linea: float | None = Field(default=None, description="Línea si la hay")
    jugador: str | None = Field(default=None, description="Jugador, solo en mercados de jugador")
    texto: str | None = Field(default=None, description="Texto tal como aparece, p.ej. 'Raphinha 1+ tiros al arco'")
    cuota: float | None = Field(default=None, description="Cuota de esta selección sola, si se ve (opcional)")


class ComboBlock(BaseModel):
    """Las selecciones de un mismo partido dentro de la combinada (un Bet Builder o una sola selección)."""

    partido: str = Field(description="id del partido de la lista o 'Local vs Visitante'")
    selecciones: list[ComboLeg]
    cuota: float | None = Field(default=None, description="Cuota de este bloque si aparece (la del Bet Builder)")


def _clean(text: str | None, size: int) -> str | None:
    text = (text or "").strip()
    return text[:size] or None


def normalize_selection(sel: str) -> str:
    low = sel.strip().lower()
    return _SELECTION_SYNONYMS.get(low, low)


def find_player(s: Session, name: str, match: m.Match) -> m.Player:
    for team_id in (match.home_team_id, match.away_team_id):
        try:
            return queries.find_player(s, name, team_id)
        except queries.NotFound:
            continue
    return queries.find_player(s, name)


COMBO_VALUE_EV = 0.03  # mismo corte de valor que la apuesta del día


def _leg(leg: ComboLeg) -> dict:
    return {"market": leg.mercado.strip().lower(), "selection": normalize_selection(leg.seleccion or ""),
            "line": leg.linea, "player": _clean(leg.jugador, 80), "text": _clean(leg.texto, 120),
            "odds": leg.cuota if leg.cuota and leg.cuota > 1 else None, "player_id": None, "prob": None}


def block_probability(model, legs: list[dict]) -> tuple[float | None, str | None, list[str]]:
    """(probabilidad, motivo si no se puede, selecciones aproximadas) de las selecciones de un mismo partido.

    Una selección: su probabilidad. Varias: las de goles y las de goles o asistencias de jugadores se calculan
    juntas con la matriz de marcadores (dependen entre sí, no se multiplican). Córners, tarjetas, remates y faltas
    no dependen solo del marcador: se multiplican como si fueran independientes y se devuelven como aproximadas.
    Cada selección de jugador lleva su `player_id`.
    """
    unsupported = [lg for lg in legs if lg["market"] == "otro"]
    if unsupported:
        return None, "fuera del modelo: " + ", ".join(lg["label"] for lg in unsupported), []
    missing = [lg["label"] for lg in legs
               if lg["market"].startswith("player_") and lg.get("player_id") not in model.players]
    if missing:
        return None, "sin proyección del jugador (no figura en la alineación o está de baja): " + ", ".join(missing), []
    if len(legs) == 1:
        lg = legs[0]
        try:
            return float(model.outcome(lg["market"], lg["selection"], lg["line"], lg.get("player_id"))
                         .effective_prob()), None, []
        except (ValueError, KeyError) as exc:
            return None, f"no se pudo calcular «{lg['label']}»: {exc}", []
    exact = [lg for lg in legs if model.combinable(lg["market"], lg["selection"], lg["line"])]
    approx = [lg for lg in legs if lg not in exact]
    # Las de goles que no se pueden combinar (líneas enteras, empate no válido) dependen del marcador: no se aproximan
    goals_apart = [lg["label"] for lg in approx if analysis.is_goal_market(lg["market"]) or lg["market"] == "dnb"]
    if goals_apart:
        return None, ("el modelo no puede calcular estas selecciones junto con las demás (pueden devolverse): "
                      + ", ".join(goals_apart)), []
    prob = 1.0
    if exact:
        joint = model.joint_prob([(lg["market"], lg["selection"], lg["line"], lg.get("player_id")) for lg in exact])
        if joint is None:
            return None, ("el modelo no puede calcular estas selecciones juntas: "
                          + ", ".join(lg["label"] for lg in exact)), []
        prob = joint
    for lg in approx:
        try:
            prob *= model.outcome(lg["market"], lg["selection"], lg["line"], lg.get("player_id")).effective_prob()
        except (ValueError, KeyError) as exc:
            return None, f"no se pudo calcular «{lg['label']}»: {exc}", []
    return prob, None, [lg["label"] for lg in approx]


def combo_summary(blocks: list[dict], total_odds: float | None) -> dict:
    """Total de la combinada: los partidos distintos son independientes, así que se multiplican."""
    evaluable = bool(blocks) and all(b["prob"] is not None for b in blocks)
    odds = total_odds
    if odds is None and blocks and all(b.get("odds") for b in blocks):
        odds = round(math.prod(b["odds"] for b in blocks), 2)
    prob = math.prod(b["prob"] for b in blocks) if evaluable else None
    ev = prob * odds - 1 if prob and odds else None
    if not evaluable:
        verdict = "no evaluable"
    elif ev is None:
        verdict = "sin cuota para comparar"
    else:
        verdict = "con valor" if ev >= COMBO_VALUE_EV else "sin valor"
    return {"total_odds": odds, "prob": round(prob, 4) if prob else None,
            "fair_odds": round(1 / prob, 2) if prob else None, "ev": round(ev, 4) if ev is not None else None,
            "evaluable": evaluable, "verdict": verdict, "approximate": any(b.get("approx") for b in blocks)}


def evaluate_blocks(s: Session, bundle, blocks_in: list[ComboBlock]) -> tuple[list[dict], list[m.Match]]:
    """Probabilidad de cada bloque (las selecciones de un partido) según el modelo. La usan las capturas y el cupón.

    La cuota de un bloque es la del Bet Builder si se conoce; si no, la de su única selección o el producto de las
    cuotas de sus selecciones (lo que pagaría como combinada simple).
    """
    tz = get_settings().tz
    out: list[dict] = []
    matches: list[m.Match] = []
    for bl in blocks_in:
        legs = [_leg(lg) for lg in bl.selecciones]
        block_odds = bl.cuota
        if block_odds is None and legs and all(lg["odds"] for lg in legs):
            block_odds = round(math.prod(lg["odds"] for lg in legs), 2)
        block = {"partido": bl.partido, "match_id": None, "match": bl.partido, "odds": block_odds, "legs": legs,
                 "prob": None, "fair_odds": None, "ev": None, "reason": None, "notes": [], "approx": []}
        out.append(block)
        try:
            match = queries.find_match(s, bl.partido)
        except queries.NotFound as exc:
            for lg in legs:
                lg["label"] = lg["text"] or lg["market"]
            block["reason"] = str(exc)
            continue
        matches.append(match)
        home, away = match.home_team.name, match.away_team.name
        block.update(match_id=match.id, match=f"{home} vs {away}", competition=match.competition.code,
                     kickoff_local=match.kickoff_utc.astimezone(tz).strftime("%Y-%m-%d %H:%M"))
        for lg in legs:
            lg["label"] = (lg["text"] or "selección sin mercado") if lg["market"] == "otro" else \
                analysis.bet_label(lg["market"], lg["selection"], lg["line"], home, away, lg["player"])
        try:
            for lg in legs:
                if lg["player"] and lg["market"].startswith("player_"):
                    lg["player_id"] = find_player(s, lg["player"], match).id
        except queries.NotFound as exc:
            block["reason"] = str(exc)
            continue
        an = analysis.analyze(s, bundle, match)
        for lg in legs:  # probabilidad de cada selección sola, como referencia
            if lg["market"] != "otro":
                try:
                    lg["prob"] = round(an.model.outcome(lg["market"], lg["selection"], lg["line"], lg["player_id"])
                                       .effective_prob(), 4)
                except (ValueError, KeyError):
                    lg["prob"] = None
        block["prob"], block["reason"], block["approx"] = block_probability(an.model, legs)
        if block["approx"]:
            block["notes"].append("aproximado: " + ", ".join(block["approx"])
                                  + " se combina como si no dependiera del resultado")
        if block["prob"] is not None:
            block["prob"] = round(block["prob"], 4)
            block["fair_odds"] = round(1 / block["prob"], 2) if block["prob"] > 0 else None
            if block_odds:
                block["ev"] = round(block["prob"] * block_odds - 1, 4)
        if an.stage != "confirmed":
            block["notes"].append("alineaciones previstas")
        if an.data_quality.get("no_market_note"):
            block["notes"].append(an.data_quality["no_market_note"])
    return out, matches
