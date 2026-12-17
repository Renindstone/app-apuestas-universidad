"""Cerrar apuestas cuando el núcleo dice cómo terminó el partido."""

from datetime import UTC, date, datetime, timedelta

import pytest
from app import liquidacion
from app.errores import ErrorApi
from app.modelos import Apuesta, Recomendacion, Seleccion, Sesion, motor
from sqlalchemy import select, text

AHORA = datetime(2026, 12, 19, 23, tzinfo=UTC)
JUGADO = AHORA - timedelta(hours=3)
CIERRE = {"odds": 1.9, "source": "pinnacle", "at": "2026-12-19T19:46:00+00:00"}


def en_partido(id, inicio=JUGADO) -> dict:
    return {"partido_id": id, "local": f"L{id}", "visitante": f"V{id}", "liga": "EPL", "liga_nombre": "Premier League", "inicio": inicio}


def apuesta(partido_id=1, inicio=JUGADO, **cambio) -> Apuesta:
    return Apuesta(**en_partido(partido_id, inicio) | dict(usuario_id=1, casa="betano", mercado="1x2", seleccion="home", cuota=2.0, importe=10.0) | cambio)


def seleccion(partido_id, posicion=0, cuota=2.0, inicio=JUGADO, **cambio) -> Seleccion:
    return Seleccion(**en_partido(partido_id, inicio) | dict(posicion=posicion, mercado="1x2", seleccion="home", cuota=cuota) | cambio)


def recomendacion(partido_id=1, inicio=JUGADO, **cambio) -> Recomendacion:
    return Recomendacion(**en_partido(partido_id, inicio) | dict(
        local_id=1, visitante_id=2, dia=date(2026, 12, 19), etapa="confirmed", mercado="1x2", seleccion="home", casa="bet365", etiqueta="x",
        cuota=1.8, probabilidad=0.65, cuota_justa=1.54, valor=0.1, confianza=0.8, importe_pct=0.01, anunciada_en=JUGADO, cuota_anunciada=2.0,
        prob_anunciada=0.65, valor_anunciado=0.1) | cambio)


def guardar(*filas):
    with Sesion.begin() as s:
        s.add_all(filas)


@pytest.fixture
def resultados(falsos):
    """`resultados[partido]`: lo que contesta el núcleo de ese partido; lo que no está, sin terminar."""
    r = {}
    falsos.respuestas["NUCLEO", "/interno/liquidaciones"] = lambda d: [
        {"match_id": p["match_id"], "kickoff_utc": p["kickoff_utc"], "result": None, "closing": None, "error": None} | r.get(p["match_id"], {}) for p in d["json"]]
    r_falsos.append(falsos)
    return r


r_falsos: list = []


def liquidar(ahora=AHORA) -> dict:
    with Sesion() as s:
        return liquidacion.liquidar(s, ahora)


def todas(modelo) -> list:
    with Sesion() as s:
        return list(s.scalars(select(modelo).order_by(modelo.id)))


def test_liquida_y_calcula_ganancia_y_clv(resultados):
    guardar(apuesta(1), apuesta(2), apuesta(3), recomendacion(1))
    resultados |= {1: {"result": "win", "closing": CIERRE}, 2: {"result": "loss"}}
    assert liquidar() == {"recomendaciones": 1, "apuestas": 2, "clv": 0}
    a, b, c = todas(Apuesta)
    assert (a.resultado, a.ganancia, a.cuota_cierre, a.clv) == ("win", 10.0, 1.9, 0.0526)
    assert (b.resultado, b.ganancia, b.clv, c.resultado, c.ganancia) == ("loss", -10.0, None, None, None)
    (r,) = todas(Recomendacion)
    assert (r.estado, r.resultado, r.casa_cierre, r.clv) == ("settled", "win", "pinnacle", 0.0526)  # con la anunciada, 2,0


def test_de_las_recomendaciones_solo_pregunta_si_el_partido_empezo(resultados):
    guardar(recomendacion(1, AHORA + timedelta(hours=2)))
    assert liquidar() == {"recomendaciones": 0, "apuestas": 0, "clv": 0} and r_falsos[-1].pedidas == []


def test_manda_los_equipos_y_la_hora_para_no_confundir_el_partido(resultados):
    guardar(apuesta(1))
    liquidar()
    (p,) = r_falsos[-1].pedidas[0][4]["json"]
    assert (p["home"], p["away"], datetime.fromisoformat(p["kickoff_utc"])) == ("L1", "V1", JUGADO)


def test_si_el_partido_cambia_de_hora_se_apunta_la_nueva(resultados):
    """Se adelantó: con la hora guardada, la apuesta esperaría hasta la antigua."""
    guardar(apuesta(1, AHORA + timedelta(days=2)), combinada(seleccion(1, inicio=AHORA + timedelta(days=2)), seleccion(2, 1)))
    resultados[1] = {"kickoff_utc": JUGADO.isoformat(), "result": "win"}
    liquidar()
    simple, _ = todas(Apuesta)
    assert (simple.inicio, simple.resultado) == (JUGADO, "win") and todas(Seleccion)[0].inicio == JUGADO


def test_aplazado_o_cancelado_se_anula(resultados):
    guardar(apuesta(1))
    resultados[1] = {"result": "void"}
    liquidar()
    assert [(a.resultado, a.ganancia) for a in todas(Apuesta)] == [("void", 0.0)]


def test_las_retiradas_que_se_anunciaron_tambien_se_liquidan(resultados):
    guardar(recomendacion(1, estado="withdrawn"), recomendacion(1, estado="withdrawn", anunciada_en=None))
    resultados[1] = {"result": "win"}
    assert liquidar()["recomendaciones"] == 1
    assert [(r.estado, r.resultado) for r in todas(Recomendacion)] == [("withdrawn", "win"), ("withdrawn", None)]


def combinada(*selecciones) -> Apuesta:
    return apuesta(mercado="combo", cuota=6.0, selecciones=list(selecciones), inicio=max(x.inicio for x in selecciones))


def test_una_combinada_perdida_no_espera_a_los_demas_partidos(resultados):
    guardar(combinada(seleccion(1), seleccion(2, 1, inicio=AHORA + timedelta(days=1))))
    resultados[1] = {"result": "loss"}
    assert liquidar()["apuestas"] == 1
    assert [(a.resultado, a.ganancia) for a in todas(Apuesta)] == [("loss", -10.0)]


def test_una_combinada_se_cierra_cuando_termina_el_ultimo(resultados):
    guardar(combinada(seleccion(1, cuota=2.0), seleccion(2, 1, cuota=3.0)))
    resultados[1] = {"result": "win"}
    assert liquidar()["apuestas"] == 0 and [x.resultado for x in todas(Seleccion)] == ["win", None]
    resultados[2] = {"result": "win"}
    assert liquidar()["apuestas"] == 1
    assert [(a.resultado, a.ganancia) for a in todas(Apuesta)] == [("win", 50.0)]


def test_guarda_el_id_nuevo_de_un_partido_fusionado(resultados):
    guardar(apuesta(1))
    resultados[1] = {"match_id": 77, "result": "win"}
    liquidar()
    assert todas(Apuesta)[0].partido_id == 77


def test_un_fallo_en_una_fila_no_frena_a_las_demas(resultados):
    guardar(apuesta(1), apuesta(2))
    resultados |= {1: {"error": "dato roto"}, 2: {"result": "win"}}
    assert liquidar()["apuestas"] == 1 and [a.resultado for a in todas(Apuesta)] == [None, "win"]


def test_si_el_nucleo_cae_en_el_segundo_lote_lo_primero_queda_y_el_resto_sigue_abierto(resultados, monkeypatch, falsos):
    monkeypatch.setattr(liquidacion, "LOTE", 2)
    guardar(*(apuesta(i) for i in (1, 2, 3)))
    resultados |= {i: {"result": "win"} for i in (1, 2, 3)}
    buena, veces = falsos.respuestas["NUCLEO", "/interno/liquidaciones"], []

    def cae_a_la_segunda(d):
        veces.append(len(d["json"]))
        if len(veces) == 2:
            raise ErrorApi(503, "SERVICIO_NO_DISPONIBLE", "NUCLEO no está disponible ahora.")
        return buena(d)

    falsos.respuestas["NUCLEO", "/interno/liquidaciones"] = cae_a_la_segunda
    with pytest.raises(ErrorApi):
        liquidar()
    assert veces == [2, 1] and [a.resultado for a in todas(Apuesta)] == ["win", "win", None]
    assert liquidar()["apuestas"] == 1  # la siguiente vuelta lo completa


def test_rellena_el_cierre_hasta_21_dias_despues(resultados):
    cerrada = dict(resultado="win", ganancia=10.0)
    guardar(apuesta(1, AHORA - timedelta(days=20), **cerrada), apuesta(1, AHORA - timedelta(days=22), **cerrada),
            recomendacion(1, estado="settled", resultado="win"), recomendacion(1, estado="settled", resultado="win", anunciada_en=None))
    resultados[1] = {"result": "win", "closing": CIERRE}
    assert liquidar() == {"recomendaciones": 0, "apuestas": 0, "clv": 2}
    assert [a.clv for a in todas(Apuesta)] == [0.0526, None] and [r.clv for r in todas(Recomendacion)] == [0.0526, None]


def test_liquidar_dos_veces_a_la_vez_no_repite_el_trabajo(resultados, falsos):
    guardar(apuesta(1))
    resultados[1] = {"result": "win"}
    with motor.connect() as otra_copia:
        otra_copia.execute(text("select pg_advisory_lock(:k)"), {"k": liquidacion.BLOQUEO})
        assert liquidar() == {"recomendaciones": 0, "apuestas": 0, "clv": 0} and falsos.pedidas == []
        otra_copia.execute(text("select pg_advisory_unlock(:k)"), {"k": liquidacion.BLOQUEO})
    assert liquidar()["apuestas"] == 1
