"""Las apuestas son de ms-apuestas: el núcleo no las guarda ni las enseña (docs/universidad/diseno.md, sección 7)."""

from apuestas.api.app import app
from apuestas.db.models import Base


def test_el_nucleo_no_tiene_tablas_ni_rutas_de_apuestas():
    assert not {"pick", "user_bet", "user_bet_leg", "odds_capture", "pick_review", "review_vote", "ai_note", "app_user"} & set(Base.metadata.tables)
    rutas = set(app.openapi()["paths"])
    assert not [r for r in rutas if r.split("/")[1] in ("picks", "bets", "performance", "bankroll", "me", "captures") or r in ("/combos", "/radar/investigate")]
    assert {"/matches", "/odds/evaluate", "/combos/evaluate", "/compare", "/week", "/radar", "/interno/candidatas", "/interno/liquidaciones"} <= rutas
