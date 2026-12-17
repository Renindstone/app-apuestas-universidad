"""Las apuestas de cada usuario: registrarlas, verlas y su rendimiento.

El usuario llega siempre de la cabecera que pone el gateway. Las entradas usan los nombres que ya manda el panel.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import cuentas, fechas, servicios
from app.config import ajustes
from app.errores import ErrorApi
from app.modelos import Apuesta, Seleccion

MAX_SELECCIONES = 20
Cuota = Annotated[float, Field(gt=1, le=10_000, allow_inf_nan=False)]
Importe = Annotated[float, Field(gt=0, le=1_000_000_000, allow_inf_nan=False)]
Linea = Annotated[float, Field(ge=-500, le=500, allow_inf_nan=False)]


def _sin_nulos(texto: str) -> str:
    if "\x00" in texto:  # PostgreSQL no los admite
        raise ValueError("carácter no válido")
    return texto


Texto = Annotated[str, AfterValidator(_sin_nulos)]
Corto = Annotated[Texto, Field(min_length=1, max_length=24)]


class PataEntrada(BaseModel):
    market: Corto
    selection: Texto = Field(min_length=1, max_length=40)
    line: Linea | None = None
    player: Texto | None = Field(None, max_length=80)
    odds: Cuota | None = None


class ApuestaEntrada(PataEntrada):
    match: Texto = Field(min_length=1, max_length=120)
    odds: Cuota
    stake: Importe
    bookmaker: Corto = "betano"
    notes: Texto | None = Field(None, max_length=1000)


class BloqueEntrada(BaseModel):
    """Las selecciones de un mismo partido."""

    match: Texto = Field(min_length=1, max_length=120)
    odds: Cuota | None = None  # la del Bet Builder, si se conoce
    legs: list[PataEntrada]


class CombinadaEntrada(BaseModel):
    blocks: list[BloqueEntrada]
    total_odds: Cuota
    stake: Importe
    bookmaker: Corto = "betano"
    notes: Texto | None = Field(None, max_length=1000)


def _exigir_linea(pata: PataEntrada) -> None:
    if cuentas.necesita_linea(pata.market) and pata.line is None:
        raise ErrorApi(400, "DATO_INVALIDO", f"Falta la línea de la apuesta ({pata.market}): sin ella no se puede liquidar.", "line")


def _copia(p: dict) -> dict:
    """Lo que se guarda del partido, para enseñar el historial aunque el núcleo esté apagado."""
    return {"partido_id": p["match_id"], "local": p["home"], "visitante": p["away"], "liga": p["competition"],
            "liga_nombre": p["competition_name"], "inicio": datetime.fromisoformat(p["kickoff_utc"])}


def registrar(s: Session, usuario_id: int, e: ApuestaEntrada, idioma: str) -> dict:
    _exigir_linea(e)
    v = servicios.llamar(servicios.NUCLEO, "POST", "/interno/evaluaciones", idioma=idioma, json=e.model_dump(exclude={"stake", "notes"}))
    a = Apuesta(usuario_id=usuario_id, **_copia(v["partido"]), casa=e.bookmaker, mercado=v["market"], seleccion=v["selection"], linea=e.line,
                jugador_id=v["player_id"], jugador=v["player"], cuota=e.odds, importe=e.stake, probabilidad=v["prob"], notas=e.notes)
    return _guardar(s, a, v["ev"], idioma)


def registrar_combinada(s: Session, usuario_id: int, e: CombinadaEntrada, idioma: str) -> dict:
    patas = [pata for b in e.blocks for pata in b.legs]
    if not 2 <= len(patas) <= MAX_SELECCIONES:
        raise ErrorApi(400, "DATO_INVALIDO", f"Una combinada lleva de 2 a {MAX_SELECCIONES} selecciones.", "blocks")
    for pata in patas:
        _exigir_linea(pata)
    v = servicios.llamar(servicios.NUCLEO, "POST", "/interno/evaluaciones/combinada", idioma=idioma,
                         json=e.model_dump(include={"blocks", "total_odds"}))
    ultimo = max((lg["partido"] for lg in v["legs"]), key=lambda p: datetime.fromisoformat(p["kickoff_utc"]))
    a = Apuesta(usuario_id=usuario_id, **_copia(ultimo), casa=e.bookmaker, mercado="combo", seleccion=f"{len(patas)} selecciones",
                cuota=e.total_odds, importe=e.stake, probabilidad=v["prob"], notas=e.notes,
                selecciones=[Seleccion(posicion=i, **_copia(lg["partido"]), mercado=lg["market"], seleccion=lg["selection"], linea=lg["line"],
                                       jugador_id=lg["player_id"], jugador=lg["player"], cuota=lg["odds"], cuota_bloque=lg["block_odds"],
                                       probabilidad=lg["prob"]) for i, lg in enumerate(v["legs"])])
    return _guardar(s, a, v["ev"], idioma)


def _guardar(s: Session, a: Apuesta, valor: float | None, idioma: str) -> dict:
    s.add(a)
    s.commit()
    return {"bet_id": a.id, "match": _titulo(a), "market": a.mercado, "selection": a.seleccion, "line": a.linea, "odds": a.cuota,
            "stake": a.importe, "model_prob": a.probabilidad and round(a.probabilidad, 3), "ev": None if valor is None else round(valor, 3),
            "bankroll": banca(s, a.usuario_id, idioma)}


def _titulo(a: Apuesta) -> str:
    return f"Combinada de {len(a.selecciones)} selecciones" if a.mercado == "combo" else a.partido


def lista(s: Session, usuario_id: int, pendientes: bool, limite: int) -> list[dict]:
    q = select(Apuesta).where(Apuesta.usuario_id == usuario_id).options(selectinload(Apuesta.selecciones))
    if pendientes:
        q = q.where(Apuesta.resultado.is_(None))
    return [_fila(a) for a in s.scalars(q.order_by(Apuesta.registrada_en.desc(), Apuesta.id.desc()).limit(limite))]


def _fila(a: Apuesta) -> dict:
    fila = {"bet_id": a.id, "match": _titulo(a), "market": a.mercado, "selection": a.seleccion, "line": a.linea, "odds": a.cuota,
            "stake": a.importe, "bookmaker": a.casa, "result": a.resultado, "profit": a.ganancia, "clv": a.clv}
    if a.mercado == "combo":
        fila["legs"] = [{"match": x.partido, "match_id": x.partido_id, "market": x.mercado, "selection": x.seleccion, "line": x.linea,
                         "odds": x.cuota, "block_odds": x.cuota_bloque, "player": x.jugador, "result": x.resultado} for x in a.selecciones]
    return fila


# --------------------------------------------------------------------------- rendimiento y banca

LIMITES = {
    "dia": {"es": "Llegaste al límite de pérdida diario ({x}). Para por hoy.", "en": "You hit the daily loss limit ({x}). Stop for today."},
    "semana": {"es": "Llegaste al límite de pérdida semanal ({x}).", "en": "You hit the weekly loss limit ({x})."},
}


def _resumen(apuestas: list[Apuesta]) -> dict:
    importe, neto = sum(a.importe for a in apuestas), sum(a.ganancia for a in apuestas)
    return {"bets": len(apuestas), "staked": round(importe, 2), "profit": round(neto, 2), "roi": round(neto / importe, 4) if importe else None,
            "hit_rate": cuentas.media([a.resultado in cuentas.ACIERTOS for a in apuestas], 3),
            "avg_odds": cuentas.media([a.cuota for a in apuestas], 2), "avg_clv": cuentas.media([a.clv for a in apuestas if a.clv is not None])}


def _tramo(cuota: float) -> str:
    for desde, hasta in ((1.0, 1.5), (1.5, 2.0), (2.0, 2.5), (2.5, 3.5)):
        if cuota < hasta:
            return f"{desde:g}-{hasta:g}"
    return "3.5+"


def rendimiento(s: Session, usuario_id: int, dias: int | None, idioma: str) -> dict:
    q = select(Apuesta).where(Apuesta.usuario_id == usuario_id, Apuesta.ganancia.is_not(None))
    if dias:
        q = q.where(Apuesta.registrada_en >= fechas.ahora() - timedelta(days=dias))
    cerradas = list(s.scalars(q))
    grupos = {"market": lambda a: a.mercado, "competition": lambda a: a.liga, "bookmaker": lambda a: a.casa, "odds_band": lambda a: _tramo(a.cuota)}
    informe: dict = {"total": _resumen(cerradas)}
    for nombre, de in grupos.items():
        partes = defaultdict(list)
        for a in cerradas:
            partes[de(a)].append(a)
        informe[nombre] = {k: _resumen(v) for k, v in partes.items()}
    return informe | {"bankroll": banca(s, usuario_id, idioma)}


def banca(s: Session, usuario_id: int, idioma: str) -> dict | None:
    """La banca que el usuario guarda en ms-usuarios, con lo ganado y perdido aquí. None si ese servicio no responde."""
    s.commit()  # no se espera a la red con una transacción abierta
    try:
        u = servicios.llamar(servicios.USUARIOS, "GET", f"/interno/usuarios/{usuario_id}")
    except ErrorApi:
        return None
    inicial, moneda = u["banca"], u["moneda"]
    ahora = fechas.ahora()
    hoy = fechas.dia_de(ahora)
    inicio_dia, _ = fechas.limites(hoy)
    inicio_semana, _ = fechas.limites(hoy - timedelta(days=hoy.weekday()))

    def suma(que, *condiciones) -> float:
        return s.scalar(select(func.coalesce(func.sum(que), 0.0)).where(Apuesta.usuario_id == usuario_id, *condiciones))

    total, dia, semana = (round(suma(Apuesta.ganancia, *c), 2) for c in (
        (), (Apuesta.registrada_en >= inicio_dia,), (Apuesta.registrada_en >= inicio_semana,)))
    pendientes = (Apuesta.resultado.is_(None),)
    limite_dia, limite_semana = (round(0 - parte * inicial, 2) for parte in (ajustes.limite_dia, ajustes.limite_semana))
    # Con la banca en 0 el límite también es 0: una cuenta nueva no ha perdido nada
    avisos = [LIMITES[cual][idioma].format(x=f"{neto:.2f} {moneda}")
              for cual, neto, limite in (("dia", dia, limite_dia), ("semana", semana, limite_semana)) if inicial > 0 and neto <= limite]
    return {"bankroll": inicial, "currency": moneda, "current": round(inicial + total, 2), "total_profit": total, "day_profit": dia,
            "week_profit": semana, "pending_bets": suma(1, *pendientes), "pending_stake": round(suma(Apuesta.importe, *pendientes), 2),
            "daily_loss_limit": limite_dia, "weekly_loss_limit": limite_semana, "warnings": avisos, "as_of": ahora.isoformat()}
