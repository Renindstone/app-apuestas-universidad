"""Los lotes llegan al núcleo en orden, una vez cada uno, aunque esté apagado un rato."""

from datetime import timedelta

import pytest
from app import candados, entrega
from app.errores import ErrorApi
from app.modelos import Ejecucion, Lote, Sesion
from sqlalchemy import select


def guardar(*tipos) -> list[str]:
    with Sesion.begin() as s:
        e = Ejecucion(fuente="fdco", tarea="x", estado="ok")
        s.add(e)
        s.flush()
        lotes = [Lote(ejecucion_id=e.id, tipo=t, contenido={"rows": [i]}) for i, t in enumerate(tipos)]
        for x in lotes:
            s.add(x)
            s.flush()
        return [str(x.id) for x in lotes]


def lotes() -> list[Lote]:
    with Sesion() as s:
        return list(s.scalars(select(Lote).order_by(Lote.orden)))


def test_el_nucleo_apagado_deja_los_lotes_en_espera_y_luego_llegan_en_orden(nucleo, reloj):
    ids = guardar("calendario", "resultados", "detalle")
    nucleo.caido = True
    assert entrega.entregar() == {"entregados": 0, "rechazados": 0, "pendientes": 3}
    assert [(x.estado, x.intentos) for x in lotes()] == [("pendiente", 1), ("pendiente", 0), ("pendiente", 0)]  # se para en el primero
    nucleo.caido = False
    assert entrega.entregar() == {"entregados": 3, "rechazados": 0, "pendientes": 0}
    assert [x["id"] for x in nucleo.recibidos] == ids and nucleo.recibidos[0]["contenido"] == {"rows": [0]}
    assert all(x.estado == "entregado" and x.entregado_en and x.error is None for x in lotes())


def test_un_lote_rechazado_no_bloquea_a_los_demas(nucleo, reloj):
    guardar("calendario", "detalle", "resultados")
    nucleo.rechaza = {"detalle"}
    assert entrega.entregar() == {"entregados": 2, "rechazados": 1, "pendientes": 0}
    assert [(x.estado, x.error) for x in lotes()] == [("entregado", None), ("error", "Lote no válido"), ("entregado", None)]
    assert entrega.entregar()["rechazados"] == 0  # y no se vuelve a intentar


def test_si_no_se_sabe_si_llego_se_reenvia_el_mismo_id(nucleo, reloj):
    (id,) = guardar("resultados")
    nucleo.corta = 1
    assert entrega.entregar()["pendientes"] == 1
    assert entrega.entregar()["entregados"] == 1
    assert [x["id"] for x in nucleo.recibidos] == [id]


def test_un_lote_que_rompe_el_nucleo_se_aparta_a_los_5_intentos(nucleo, reloj, monkeypatch):
    """Si siempre da error 500, no puede dejar la cola parada para siempre."""
    guardar("detalle", "resultados")
    normal = nucleo.llamar

    def rompe(*a, **k):
        if k["json"]["tipo"] == "detalle":
            raise ErrorApi(502, "ERROR_DEL_SERVICIO", "NUCLEO falló al procesarlo.")
        return normal(*a, **k)

    monkeypatch.setattr(entrega.servicios, "llamar", rompe)
    for _ in range(4):
        assert entrega.entregar()["pendientes"] == 2
    assert entrega.entregar() == {"entregados": 1, "rechazados": 1, "pendientes": 0}


def test_dos_copias_del_servicio_no_entregan_a_la_vez(nucleo, reloj):
    guardar("resultados")
    with candados.candado(candados.ENTREGA) as mio:
        assert mio and entrega.entregar() == {"entregados": 0, "rechazados": 0, "pendientes": 1} and nucleo.recibidos == []
    assert entrega.entregar()["entregados"] == 1


def test_los_entregados_se_borran_a_los_7_dias_y_los_de_error_se_quedan(nucleo, reloj):
    guardar("calendario", "detalle")
    nucleo.rechaza = {"detalle"}
    entrega.entregar()
    reloj.hora += timedelta(days=6, hours=23)
    entrega.entregar()
    assert len(lotes()) == 2
    reloj.hora += timedelta(hours=2)
    entrega.entregar()
    assert [x.estado for x in lotes()] == ["error"]


def test_un_500_del_nucleo_no_se_confunde_con_que_este_apagado(red, monkeypatch):
    import httpx
    from app import servicios

    directorio = servicios.Directorio()
    directorio.guardar({"NUCLEO": ["http://n1:8084"]})
    monkeypatch.setattr(servicios, "directorio", directorio)
    monkeypatch.setattr(servicios, "_caidos", {})
    monkeypatch.setattr(servicios, "cliente", httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(500, json={"error": "x", "detalle": "y"}))))
    with pytest.raises(ErrorApi) as e:
        servicios.llamar("NUCLEO", "POST", "/interno/carga/lotes", json={})
    assert (e.value.estado, e.value.codigo) == (502, "ERROR_DEL_SERVICIO")


def test_cada_lote_dice_cuando_se_descargo(nucleo, reloj):
    guardar("detalle")
    entrega.entregar()
    assert nucleo.recibidos[0]["creado_en"] == lotes()[0].creado_en.isoformat()
