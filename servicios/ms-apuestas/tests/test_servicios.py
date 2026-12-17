"""Cómo encuentra este servicio a los demás y qué hace cuando no contestan."""

import httpx
import pytest
from app import main, servicios
from app.errores import ErrorApi
from fastapi.testclient import TestClient

EUREKA = {"applications": {"application": [{"name": "NUCLEO", "instance": [
    {"hostName": "n1", "port": {"$": 8084}, "status": "UP"}, {"hostName": "n2", "port": {"$": 8084}, "status": "DOWN"}]}]}}


@pytest.fixture
def red(monkeypatch):
    """`red.contesta`: lo que responde el servicio; `red.pedidas`: lo que se le pidió."""
    class Red:
        contesta = staticmethod(lambda _r: httpx.Response(200, json={"ok": True}))
        pedidas: list = []

    def responder(r):
        Red.pedidas.append(r)
        return Red.contesta(r)

    Red.pedidas = []
    directorio = servicios.Directorio()
    directorio.guardar(servicios.Directorio.leer(EUREKA))
    monkeypatch.setattr(servicios, "directorio", directorio)
    monkeypatch.setattr(servicios, "_caidos", {})
    monkeypatch.setattr(servicios, "cliente", httpx.Client(transport=httpx.MockTransport(responder)))
    return Red


def test_sin_clave_interna_responde_403():
    r = TestClient(main.app).get("/mias", headers={"X-Usuario-Id": "1"})
    assert (r.status_code, r.json()["error"]) == (403, "NO_INTERNO")
    assert TestClient(main.app).get("/health").status_code == 200


def test_busca_la_direccion_en_eureka_y_recuerda_la_ultima(red):
    assert servicios.llamar("NUCLEO", "GET", "/interno/x", idioma="en", params={"dia": "2026-12-19"}) == {"ok": True}
    r = red.pedidas[0]
    assert str(r.url) == "http://n1:8084/interno/x?dia=2026-12-19"  # solo las copias encendidas
    assert (r.headers["x-clave-interna"], r.headers["accept-language"]) == ("interna", "en")
    servicios.directorio.guardar({})  # Eureka recién reiniciado: todavía no conoce a nadie
    assert servicios.llamar("NUCLEO", "GET", "/interno/x") == {"ok": True}


def test_si_el_nucleo_no_contesta_responde_503_con_su_nombre(red):
    def cae(_r):
        raise httpx.ConnectError("apagado")

    def tarda(_r):
        raise httpx.ReadTimeout("lento")

    for fallo in (cae, tarda, lambda _r: httpx.Response(500, text="uf")):
        red.contesta = staticmethod(fallo)
        with pytest.raises(ErrorApi) as e:
            servicios.llamar("NUCLEO", "GET", "/interno/x")
        assert (e.value.estado, e.value.codigo) == (503, "SERVICIO_NO_DISPONIBLE") and "NUCLEO" in e.value.detalle
    with pytest.raises(ErrorApi) as e:
        servicios.llamar("MS-USUARIOS", "GET", "/x")  # Eureka no lo conoce
    assert "MS-USUARIOS" in e.value.detalle


def test_los_errores_de_datos_del_otro_servicio_llegan_tal_cual(red):
    red.contesta = staticmethod(lambda _r: httpx.Response(404, json={"error": "NO_ENCONTRADO", "detalle": "No existe el partido 9"}))
    with pytest.raises(ErrorApi) as e:
        servicios.llamar("NUCLEO", "POST", "/interno/evaluaciones", json={})
    assert (e.value.estado, e.value.codigo, e.value.detalle) == (404, "NO_ENCONTRADO", "No existe el partido 9")


def test_el_corte_sale_de_las_mismas_variables_que_el_nucleo(monkeypatch):
    from app.config import Ajustes

    monkeypatch.setenv("APUESTAS_PICK_MIN_PROB", "0.7")
    a = Ajustes()
    assert (a.prob_min, a.cuota_min, a.cuota_max, a.valor_min, a.confianza_min, a.lista_cuota_min) == (0.7, 1.5, 2.6, 0.03, 0.5, 1.2)


def test_a_un_servicio_apagado_no_se_le_pregunta_en_cada_peticion(red, monkeypatch):
    """Cada intento son 2 segundos de espera: sin esto, «Mis apuestas» iría lenta con ms-usuarios apagado."""
    hora = [100.0]
    monkeypatch.setattr(servicios, "reloj", lambda: hora[0])

    def cae(_r):
        raise httpx.ConnectTimeout("apagado")

    red.contesta = staticmethod(cae)
    for _ in range(3):
        with pytest.raises(ErrorApi):
            servicios.llamar("NUCLEO", "GET", "/interno/x")
    assert len(red.pedidas) == 1  # una sola copia, un solo intento
    red.contesta = staticmethod(lambda _r: httpx.Response(200, json={"ok": True}))
    hora[0] += 11  # pronto se vuelve a probar, por si ya se encendió
    assert servicios.llamar("NUCLEO", "GET", "/interno/x") == {"ok": True}
