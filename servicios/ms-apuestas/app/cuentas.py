"""Las cuentas de las apuestas: ganancia, combinadas, CLV y contador de aciertos. Solo cálculo: ni base de datos ni red."""

from app.config import LIMA

# Cuánto se gana (o se pierde) según el resultado. Las medias salen de los hándicaps de cuarto de gol
PARTE = {"win": 1.0, "half_win": 0.5, "push": 0.0, "void": 0.0, "half_loss": -0.5, "loss": -1.0}
ACIERTOS, FALLOS = ("win", "half_win"), ("loss", "half_loss")


def necesita_linea(mercado: str) -> bool:
    """Los hándicaps y los Más/Menos no se pueden liquidar sin su línea. Los de jugador usan 0,5 si no la llevan."""
    return mercado.lower().split("_", 1)[0] in ("ah", "eh", "ou")


def ganancia(resultado: str, importe: float, cuota: float) -> float:
    parte = PARTE[resultado]
    return round(importe * parte * (cuota - 1) if parte > 0 else importe * parte, 2)


def ganancia_combinada(importe: float, cuota_total: float, selecciones: list[tuple[str | None, float | None]]) -> tuple[str, float] | None:
    """Resultado y ganancia a partir de (resultado, cuota) de cada selección; None si aún faltan partidos.

    Basta una perdida para perderla. Si alguna se devuelve o sale a medias, la cuota total se ajusta en proporción a la
    cuota de esa selección, como hacen las casas; si no se conoce su cuota, se deja la total.
    """
    resultados = [r for r, _ in selecciones]
    if "loss" in resultados:
        return "loss", round(-importe, 2)
    if None in resultados:
        return None
    if all(r in ("push", "void") for r in resultados):
        return "void", 0.0
    ajuste = 1.0
    for resultado, cuota in selecciones:
        if resultado != "win" and cuota and cuota > 1:
            ajuste *= {"push": 1 / cuota, "void": 1 / cuota, "half_win": (1 + cuota) / (2 * cuota), "half_loss": 0.5 / cuota}[resultado]
    neto = round(importe * cuota_total * ajuste - importe, 2)
    return ("win" if neto > 0 else "push" if neto == 0 else "half_loss"), neto


def clv(tomada: float, cierre: float) -> float:
    """Cuánto mejor fue la cuota tomada que la justa del cierre. Más de 0: se consiguió mejor precio que el mercado."""
    return round(tomada / cierre - 1, 4)


def cuota_tomada(r) -> float:
    """La cuota que se anunció (la que se habría jugado); si no se anunció, la del último cálculo."""
    return r.cuota_anunciada or r.cuota


def media(valores: list[float], decimales: int = 4) -> float | None:
    return round(sum(valores) / len(valores), decimales) if valores else None


def contador(filas) -> dict:
    """Aciertos de unas recomendaciones, con 1 unidad en cada una. Las devueltas no cuentan en el porcentaje de acierto."""
    cerradas = [r for r in filas if r.resultado is not None]
    aciertos = sum(r.resultado in ACIERTOS for r in cerradas)
    fallos = sum(r.resultado in FALLOS for r in cerradas)
    neto = sum(ganancia(r.resultado, 1.0, cuota_tomada(r)) for r in cerradas)
    clvs = [r.clv for r in cerradas if r.clv is not None]
    desde = min((r.creada_en for r in filas), default=None)
    return {
        "since": desde and desde.astimezone(LIMA).date().isoformat(),
        "settled": len(cerradas), "hits": aciertos, "misses": fallos, "pushes": len(cerradas) - aciertos - fallos,
        "pending": len(filas) - len(cerradas), "hit_rate": round(aciertos / (aciertos + fallos), 3) if aciertos + fallos else None,
        "profit_units": round(neto, 2), "roi": round(neto / len(cerradas), 4) if cerradas else None,
        "avg_clv": media(clvs), "with_clv": len(clvs),
    }
