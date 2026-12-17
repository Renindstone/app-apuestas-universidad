"""Lo que se sabe de un partido, sin importar de qué fuente salió. Es lo que viaja en los lotes: los campos son los que el
núcleo espera (src/apuestas/ingest/datos.py).

`FM*` viene de BSD y sus `id` son los de ella; `FD*`, de football-data, que no tiene: allí se reconoce por nombres y fecha.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


def a_json(x: Any) -> dict:
    return json.loads(json.dumps(asdict(x), default=datetime.isoformat))


@dataclass
class FMMatch:
    id: int
    kickoff_utc: datetime
    home_id: int
    home_name: str
    away_id: int
    away_name: str
    round: str | None
    status: str
    home_goals: int | None
    away_goals: int | None
    home_goals_ht: int | None = None
    away_goals_ht: int | None = None
    referee: str | None = None
    referee_country: str | None = None


@dataclass
class FMPlayer:
    id: int
    name: str
    team_id: int
    position: str | None
    is_starter: bool
    market_value: float | None
    season_rating: float | None
    shirt: int | None = None
    # Posición en el campo (0-1): x a lo ancho, y desde la portería propia
    x: float | None = None
    y: float | None = None


@dataclass
class FMUnavailable:
    id: int
    name: str
    team_id: int
    kind: str
    reason: str | None
    expected_return: str | None
    market_value: float | None
    season_rating: float | None


@dataclass
class FMDetails:
    id: int
    finished: bool
    cancelled: bool
    kickoff_utc: datetime
    home_id: int
    away_id: int
    home_goals: int | None
    away_goals: int | None
    home_goals_ht: int | None
    away_goals_ht: int | None
    referee: str | None
    referee_country: str | None
    lineup_type: str | None  # predicted | confirmed | None (ver LINEUP_CONFIRMED)
    players: list[FMPlayer] = field(default_factory=list)
    unavailable: list[FMUnavailable] = field(default_factory=list)
    team_stats: dict[int, dict[str, float]] = field(default_factory=dict)  # team_id -> stats
    player_stats: dict[int, dict[str, Any]] = field(default_factory=dict)  # player_id -> stats
    cards: dict[int, dict[str, int]] = field(default_factory=dict)  # player_id -> {yellow, red}
    team_info: dict[int, dict[str, Any]] = field(default_factory=dict)  # team_id -> {formation, coach}


@dataclass
class FDOdds:
    bookmaker: str
    market: str  # 1x2 | ou_goals | ah
    selection: str
    line: float | None
    price: float
    kind: str  # opening | closing


@dataclass
class FDRow:
    div: str
    kickoff_utc: datetime
    home: str
    away: str
    referee: str | None
    season: int | None = None  # año de inicio (solo en las ligas extra; "2025/2026" -> 2025, "2025" -> 2025)
    home_goals: int | None = None
    away_goals: int | None = None
    home_goals_ht: int | None = None
    away_goals_ht: int | None = None
    stats: dict[str, dict[str, float]] = field(default_factory=dict)  # "home"/"away" -> stat -> value
    odds: list[FDOdds] = field(default_factory=list)
