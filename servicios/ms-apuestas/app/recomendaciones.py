"""La apuesta del día.

El núcleo evalúa las cuotas; aquí se aplica el corte, se elige y se guarda. La apuesta del día no es la más probable, sino la
de más valor por confianza entre las que pasan el corte. Si ninguna lo pasa, ese día no hay.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import cuentas, fechas, servicios
from app.config import ajustes
from app.errores import ErrorApi
from app.modelos import Recomendacion as R

AVISOS = {
    # El panel quita el principio, hasta los dos puntos, y enseña el resto bajo el titular
    "sin_apuesta": {
        "es": "Hoy no hay apuesta del día: ninguna apuesta supera los umbrales de probabilidad, valor y confianza. No apostar "
              "también es una decisión rentable.",
        "en": "No bet of the day today: no bet beats the probability, value and confidence thresholds. Not betting is also a "
              "profitable decision."},
    "sin_cuotas": {
        "es": "Hoy no hay apuesta del día: aún no hay cuotas vigentes de bet365 ni Betano para estos partidos. Se descargan a las "
              "08:30; recalcula más tarde.",
        "en": "No bet of the day today: there are no current bet365 or Betano odds for these matches yet. They are downloaded at "
              "08:30; recalculate later."},
    "retirada": {
        "es": "La apuesta del día anterior se retiró: perdió valor con la nueva información",
        "en": "The earlier bet of the day was withdrawn: it lost value with the new information"},
    "cuenta": {
        "es": "Para los aciertos cuenta «{etiqueta}» en {partido}: la de más valor por confianza de las que hoy fueron apuesta "
              "del día.",
        "en": "The record counts “{etiqueta}” in {partido}: the highest value-times-confidence of today's bets of the day."},
    "sin_referencia": {
        "es": "Sin cuota de referencia: ni Pinnacle ni el cierre de bet365 tenían esta línea antes del partido",
        "en": "No reference odds: neither Pinnacle nor the bet365 closing line had this line before kick-off"},
}


def pasa_corte(b: dict) -> bool:
    return bool(b["eligible"] and b["goal_market"] and ajustes.cuota_min <= b["odds"] <= ajustes.cuota_max
                and b["prob"] >= ajustes.prob_min and b["ev"] >= ajustes.valor_min and b["confidence"] >= ajustes.confianza_min)


def puntos(b: dict) -> float:
    return b["ev"] * b["confidence"]


def _clave_de(b: dict) -> tuple:
    return b["match_id"], b["market"], b["selection"], b["line"], b["bookmaker"]


def _clave(r: R) -> tuple:
    return r.partido_id, r.mercado, r.seleccion, r.linea, r.casa


def _bloquear(s: Session, dia: date) -> None:
    """Dos personas pueden abrir «Hoy» a la vez: una espera a la otra para no repetir apuestas ni elegir dos."""
    s.execute(select(func.pg_advisory_xact_lock(7_000_000 + dia.toordinal())))


def _guardar(s: Session, guardadas: dict[tuple, R], p: dict, b: dict, dia: date, ahora: datetime, idioma: str) -> None:
    r = guardadas.get(_clave_de(b))
    if r is None:
        r = guardadas[_clave_de(b)] = R(partido_id=b["match_id"], dia=dia, mercado=b["market"], seleccion=b["selection"],
                                        linea=b["line"], casa=b["bookmaker"], creada_en=ahora, motivos=b["reasons"], etiqueta=b["label"])
        s.add(r)
    elif idioma == "es":
        r.motivos, r.etiqueta = b["reasons"], b["label"]
    r.estado = "open"  # si se había retirado y recupera el valor, se reabre
    r.local, r.visitante, r.local_id, r.visitante_id = p["home"], p["away"], p["home_id"], p["away_id"]
    r.liga, r.liga_nombre, r.inicio = p["competition"], p["competition_name"], datetime.fromisoformat(p["kickoff_utc"])
    r.etapa, r.cuota, r.probabilidad, r.cuota_justa = p["stage"], b["odds"], b["prob"], b["fair_odds"]
    r.valor, r.confianza, r.importe_pct, r.pasa_corte = b["ev"], b["confidence"], b["stake_pct"], pasa_corte(b)
    if r.pasa_corte and r.anunciada_en is None:
        r.anunciada_en, r.cuota_anunciada, r.prob_anunciada, r.valor_anunciado = ahora, r.cuota, r.probabilidad, r.valor


def _anunciar_del_dia(s: Session, r: R, nuevos: float) -> None:
    """Durante el día la elegida puede cambiar, pero para los aciertos cuenta una sola: la de más puntos de las que lo fueron,
    aunque luego se retirara. Se decide sin mirar el resultado."""
    r.puntos_del_dia = max(nuevos, r.puntos_del_dia or nuevos)
    s.flush()
    rivales = s.scalars(select(R).where(R.dia == r.dia, R.puntos_del_dia.is_not(None))).all()
    mejor = max(rivales, key=lambda x: x.puntos_del_dia)
    for x in rivales:
        x.cuenta_del_dia = x is mejor


def _fila_del_dia(r: R, viva: dict | None, partido: dict | None) -> dict:
    return {
        "pick_id": r.id, "match_id": r.partido_id, "match": r.partido, "home_id": r.local_id, "away_id": r.visitante_id,
        "competition": r.liga_nombre, "kickoff_local": fechas.local(r.inicio), "market": r.mercado, "selection": r.seleccion,
        "line": r.linea, "bookmaker": r.casa, "odds": r.cuota, "prob": round(r.probabilidad, 3), "fair_odds": round(r.cuota_justa, 2),
        "ev": round(r.valor, 3), "confidence": round(r.confianza, 2), "stake_pct": r.importe_pct, "stage": r.etapa,
        "reasons": viva["reasons"] if viva else r.motivos, "alerts": partido["alerts"] if partido else [],
    }


def calcular(s: Session, dia: date, candidatas: dict, ahora: datetime, idioma: str) -> dict:
    """Guarda las cuotas con valor de ese día, elige la apuesta del día y devuelve el informe que enseña el panel."""
    partidos = {p["match_id"]: p for p in candidatas["matches"]}
    por_jugar = {i for i, p in partidos.items() if datetime.fromisoformat(p["kickoff_utc"]) > ahora}
    avisos, con_valor, elegibles, vivas = [], [], [], {}
    _bloquear(s, dia)
    # Las retiradas van primero: si de una misma cuota hay una abierta, es la que se queda
    guardadas = {_clave(r): r for r in s.scalars(select(R).where(
        R.partido_id.in_(partidos), R.resultado.is_(None),
        (R.estado == "open") | ((R.estado == "withdrawn") & (R.dia == dia))).order_by(R.estado.desc()))}
    for b in candidatas["bets"]:
        if b["match_id"] not in por_jugar:
            continue
        p = partidos[b["match_id"]]
        vivas[_clave_de(b)] = b
        _guardar(s, guardadas, p, b, dia, ahora, idioma)
        if b["odds"] >= ajustes.lista_cuota_min and b["prob"] >= ajustes.prob_min:
            con_valor.append({**b, "match": f"{p['home']} vs {p['away']}", "rivalry": p["rivalry"], "alerts": p["alerts"],
                              "qualifies": pasa_corte(b)})
        if pasa_corte(b):
            elegibles.append(b)
    s.flush()

    # Retirar las abiertas que ya no tienen valor (por ejemplo, tras conocerse la alineación)
    desde, hasta = fechas.limites(dia)
    for r in s.scalars(select(R).where(R.estado == "open", R.inicio >= desde, R.inicio < hasta, R.inicio > ahora)):
        if _clave(r) not in vivas:
            r.estado = "withdrawn"
            if r.es_del_dia:
                r.es_del_dia = False
                avisos.append(AVISOS["retirada"][idioma])
    s.flush()

    elegida = s.scalar(select(R).where(R.dia == dia, R.es_del_dia, R.estado.in_(["open", "settled"])))
    if elegida is None or (elegida.inicio > ahora and elegida.estado == "open"):  # si ya empezó, no se cambia
        if elegida:
            elegida.es_del_dia = False
        elegida = None
        if elegibles:
            mejor = max(elegibles, key=puntos)
            elegida = guardadas[_clave_de(mejor)]
            elegida.es_del_dia = True
            # La víspera se enseña una candidata, sin alineaciones: no cuenta como la apuesta de ese día
            if dia == fechas.dia_de(ahora):
                _anunciar_del_dia(s, elegida, puntos(mejor))
        else:
            avisos.append(AVISOS["sin_cuotas" if partidos and not candidatas["has_odds"] else "sin_apuesta"][idioma])
    s.flush()
    contada = s.scalar(select(R).where(R.dia == dia, R.cuenta_del_dia))
    if contada and contada is not elegida:
        etiqueta = vivas.get(_clave(contada), {}).get("label", contada.etiqueta)
        avisos.append(AVISOS["cuenta"][idioma].format(etiqueta=etiqueta, partido=contada.partido))
    informe = {
        "date": dia.isoformat(),
        "pick_of_day": elegida and _fila_del_dia(elegida, vivas.get(_clave(elegida)), partidos.get(elegida.partido_id)),
        "value_bets": sorted(con_valor, key=lambda v: (not v["qualifies"], -v["ev"])),
        "props_to_check": candidatas["props_to_check"], "matches": candidatas["matches"], "notes": avisos,
    }
    s.commit()
    return informe


def del_dia(s: Session, dia: date | None, idioma: str) -> dict:
    hoy = fechas.dia_de(fechas.ahora())
    dia = dia or hoy
    if abs((dia - hoy).days) > 3650:
        raise ErrorApi(400, "DATO_INVALIDO", "Ese día no es válido.", "dia")
    if dia < hoy:
        return pasado(s, dia)
    # Primero se pregunta y después se abre la base: nadie espera a la red con el día bloqueado
    candidatas = servicios.llamar(servicios.NUCLEO, "GET", "/interno/candidatas", idioma=idioma, params={"dia": dia.isoformat()})
    return calcular(s, dia, candidatas, fechas.ahora(), idioma)


def pasado(s: Session, dia: date) -> dict:
    """Un día que ya pasó, solo con lo guardado: funciona con el núcleo apagado."""
    filas = s.scalars(select(R).where(R.dia == dia, R.cuota >= ajustes.lista_cuota_min,
                                      (R.probabilidad >= ajustes.prob_min) | R.cuenta_del_dia)).all()
    filas = sorted(filas, key=lambda r: (not (r.pasa_corte and r.estado != "withdrawn"), -r.valor))
    contada = next((r for r in filas if r.cuenta_del_dia), None)
    return {
        "date": dia.isoformat(),
        "pick_of_day": contada and {
            "pick_id": contada.id, "match_id": contada.partido_id, "match": contada.partido, "market": contada.mercado,
            "selection": contada.seleccion, "line": contada.linea, "odds": contada.cuota, "ev": contada.valor,
            "result": contada.resultado, "clv": contada.clv},
        "value_bets": [{
            "match": r.partido, "market": r.mercado, "selection": r.seleccion, "line": r.linea, "odds": r.cuota,
            "ev": round(r.valor, 3), "prob": round(r.probabilidad, 3), "confidence": round(r.confianza, 2), "status": r.estado,
            "result": r.resultado, "qualifies": r.pasa_corte, "is_pick_of_day": r.cuenta_del_dia, "clv": r.clv} for r in filas],
    }


# --------------------------------------------------------------------------- aciertos


def contador(s: Session) -> dict:
    """Aciertos de la apuesta del día desde el principio: una por día, con la cuota anunciada."""
    return cuentas.contador(s.scalars(select(R).where(R.cuenta_del_dia)).all())


def historial(s: Session, dias: int) -> dict:
    """Las apuestas del día ya liquidadas, con 1 unidad en cada una."""
    desde = fechas.dia_de(fechas.ahora()) - timedelta(days=dias)
    filas = s.scalars(select(R).where(R.resultado.is_not(None), R.cuenta_del_dia, R.dia >= desde).order_by(R.dia)).all()
    neto = sum(cuentas.ganancia(r.resultado, 1.0, cuentas.cuota_tomada(r)) for r in filas)
    return {
        "picks": len(filas), "profit_units": round(neto, 2), "roi": round(neto / len(filas), 4) if filas else None,
        "hit_rate": cuentas.media([r.resultado in cuentas.ACIERTOS for r in filas], 3),
        "avg_clv": cuentas.media([r.clv for r in filas if r.clv is not None]),
        "last": [{"pick_id": r.id, "date": r.dia.isoformat(), "match": r.partido, "market": r.mercado, "selection": r.seleccion,
                  "line": r.linea, "odds": cuentas.cuota_tomada(r), "result": r.resultado, "clv": r.clv} for r in filas[-10:]],
    }


def _referencia(r: R) -> dict | None:
    """De dónde salió la cuota de cierre y cuánto antes del partido se vio."""
    if not r.casa_cierre:
        return None
    return {"book": r.casa_cierre, "kind": "closing" if r.cierre_en >= r.inicio else "live",
            "minutes_before": max(0, round((r.inicio - r.cierre_en).total_seconds() / 60))}


def corte(s: Session, dias: int, idioma: str) -> dict:
    """Todas las que pasaron el corte, no solo la apuesta del día. Cuenta lo anunciado, aunque luego se retirara."""
    filas = s.scalars(select(R).where(R.anunciada_en.is_not(None))).all()
    desde = fechas.dia_de(fechas.ahora()) - timedelta(days=dias)
    ultimas = sorted((r for r in filas if r.dia >= desde), key=lambda r: (r.inicio, r.valor), reverse=True)
    return {"record": cuentas.contador(filas), "picks": [{
        "pick_id": r.id, "date": r.dia.isoformat(), "match_id": r.partido_id, "kickoff_local": fechas.local(r.inicio),
        "match": r.partido, "market": r.mercado, "selection": r.seleccion, "line": r.linea, "bookmaker": r.casa,
        "odds": cuentas.cuota_tomada(r), "prob": round(r.prob_anunciada, 3), "ev": round(r.valor_anunciado, 3),
        "confidence": round(r.confianza, 2), "is_pick_of_day": r.cuenta_del_dia, "status": r.estado, "result": r.resultado,
        "clv": r.clv, "closing_odds": r.cuota_cierre, "clv_ref": _referencia(r),
        "clv_note": AVISOS["sin_referencia"][idioma] if r.estado == "settled" and r.clv is None else None,
        "profit_units": cuentas.ganancia(r.resultado, 1.0, cuentas.cuota_tomada(r)) if r.resultado else None,
    } for r in ultimas]}


def por_que_fallo(s: Session, id: int, idioma: str) -> dict:
    r = s.get(R, id)
    if r is None or not r.cuenta_del_dia or r.resultado not in cuentas.FALLOS:
        raise ErrorApi(404, "NO_ENCONTRADO", "No es una apuesta del día perdida.")
    partido = servicios.llamar(servicios.NUCLEO, "GET", "/interno/recomendacion-fallida", idioma=idioma,
                               params={"match_id": r.partido_id, "creada_en": r.creada_en.isoformat()})
    return {"pick_id": r.id, "result": r.resultado, **partido}
