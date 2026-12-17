"""Cuotas del día ya evaluadas, para que ms-apuestas elija, y la referencia con que mide sus cuotas."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from apuestas.config import get_settings
from apuestas.core.competitions import FULL
from apuestas.db import models as m
from apuestas.db.session import session_scope
from apuestas.ingest import store
from apuestas.models.fitting import ModelBundle, load_bundle
from apuestas.services import predictions, radar
from apuestas.services.analysis import (
    BetEval,
    MatchAnalysis,
    analyze,
    book_fair_prob,
    is_goal_market,
)

log = logging.getLogger(__name__)


def local_day_bounds(day: date) -> tuple[datetime, datetime]:
    tz = get_settings().tz
    start = datetime.combine(day, time(0, 0), tz).astimezone(UTC)
    return start, start + timedelta(days=1)


def today_local() -> date:
    return datetime.now(get_settings().tz).date()


def matches_for_day(s: Session, day: date) -> list[m.Match]:
    start, end = local_day_bounds(day)
    codes = [c.code for c in FULL]
    return list(s.scalars(
        select(m.Match).join(m.Competition, m.Competition.id == m.Match.competition_id)
        .where(m.Competition.code.in_(codes), m.Match.kickoff_utc >= start, m.Match.kickoff_utc < end,
               m.Match.status.in_(["scheduled", "finished"]))
        .order_by(m.Match.kickoff_utc)
    ))


def qualifies(b: BetEval) -> bool:
    """El mismo corte que aplica ms-apuestas, para decir «APOSTAR» en Evaluar cuota. Los valores salen de las mismas variables."""
    st = get_settings()
    return bool(
        b.eligible
        and is_goal_market(b.market)
        and st.pick_min_odds <= b.odds <= st.pick_max_odds
        and b.prob >= st.pick_min_prob
        and b.ev >= st.pick_min_ev
        and b.confidence >= st.pick_min_confidence
    )


def _analyses(s: Session, bundle: ModelBundle, day: date) -> list[MatchAnalysis]:
    out = []
    for match in matches_for_day(s, day):
        if match.status != "scheduled":
            continue
        try:
            out.append(analyze(s, bundle, match))
        except Exception:  # noqa: BLE001 - un partido raro no debe tumbar el informe del día
            log.exception("No se pudo analizar el partido %s", match.id)
    return out


def _alerts(s: Session, analyses: list[MatchAnalysis], now: datetime) -> dict[int, list[dict]]:
    try:
        flagged = radar.flagged_now()
        return {an.match.id: radar.alerts_for_match(s, an.match, now, flagged) for an in analyses}
    except Exception:  # noqa: BLE001 - sin radar el informe del día sigue sirviendo
        log.exception("No se pudieron calcular los avisos del radar")
        return {}


def candidates(day: date) -> dict:
    """Los partidos del día y todas las cuotas con valor, ya evaluadas. Elegir entre ellas es de ms-apuestas."""
    bundle = load_bundle()
    now = datetime.now(UTC)
    with session_scope() as s:
        # Aquí, y no al descargar: si ms-carga-datos está apagado, lo viejo también tiene que dejar de contar
        store.expire_stale(s)
        analyses = _analyses(s, bundle, day)
        # Previa de cada partido que aún no empezó (la última antes del inicio queda para el resumen de la semana)
        for an in analyses:
            predictions.store(s, an, bundle, now)
        alerts = _alerts(s, analyses, now)
        out: dict = {"date": day.isoformat(), "has_odds": any(an.bets for an in analyses), "matches": [], "bets": [],
                     "props_to_check": []}
        for an in analyses:
            mt = an.match
            home, away = mt.home_team.name, mt.away_team.name
            out["matches"].append({
                "match_id": mt.id, "competition": mt.competition.code, "competition_name": mt.competition.name,
                "kickoff_utc": mt.kickoff_utc.isoformat(),
                "kickoff_local": mt.kickoff_utc.astimezone(get_settings().tz).strftime("%H:%M"),
                "home": home, "away": away, "home_id": mt.home_team_id, "away_id": mt.away_team_id, "stage": an.stage,
                "difficulty": {"home": an.difficulty["home"]["ajustada"], "away": an.difficulty["away"]["ajustada"]},
                "1x2": an.model.summary()["1x2"], "rivalry": an.rivalry["name"] if an.rivalry else None,
                "alerts": alerts.get(mt.id, []),
            })
            out["bets"] += [{**b.to_dict(), "match_id": mt.id, "label": b.label(home, away), "eligible": b.eligible,
                             "goal_market": is_goal_market(b.market)} for b in an.bets if b.ev > 0]
            out["props_to_check"] += [{**p, "match_id": mt.id, "match": f"{home} vs {away}"} for p in an.min_odds_props[:6]]
    return out


# Referencias del CLV, de la más fiable a la menos, siempre sin margen: el cierre de las casas afiladas
# (football-data), el último precio de Pinnacle antes del inicio (OddsPapi, si se usa) y el cierre de bet365. football-data solo trae
# el cierre de 1X2, Más/Menos 2.5 y hándicap asiático de las ligas, y días después del partido.
CLV_REFERENCES = (("pinnacle", "closing"), ("betfair_ex", "closing"), ("pinnacle", "live"), ("bet365", "closing"))


def closing_reference(s: Session, match: m.Match, market: str, selection: str,
                      line: float | None) -> tuple[float, str, datetime] | None:
    """Cuota justa de referencia para el CLV: (cuota sin margen, casa, cuándo se vio ese precio por primera vez)."""
    rows = s.scalars(select(m.OddsSnapshot).where(
        m.OddsSnapshot.match_id == match.id, m.OddsSnapshot.market == market,
        m.OddsSnapshot.bookmaker.in_({b for b, _ in CLV_REFERENCES}),
        (m.OddsSnapshot.kind == "closing") | (m.OddsSnapshot.captured_at < match.kickoff_utc),
    ).order_by(m.OddsSnapshot.captured_at)).all()
    for book, kind in CLV_REFERENCES:
        latest = {(r.selection, r.line): r for r in rows if r.bookmaker == book and r.kind == kind}
        prob = book_fair_prob(list(latest.values()), book, market, selection, line)
        if prob:
            return round(1 / prob, 3), book, latest[(selection, line)].captured_at
    return None


