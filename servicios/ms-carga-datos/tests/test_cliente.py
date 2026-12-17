"""Descargas educadas: ritmo, caché, reintentos y saber parar."""

import gzip
import socket

import httpx
import pytest
from app import cliente

FD, OTRO = "https://www.football-data.co.uk/fixtures.csv", "https://sports.bzzoiro.com/api/v2/events/"


def falla(error):
    def contestar(r):
        raise error(r) if callable(error) else error
    return staticmethod(contestar)


def test_un_sitio_que_no_conecta_se_salta_media_hora(red, monkeypatch):
    red.contesta = falla(lambda r: httpx.ConnectTimeout("timed out", request=r))
    with pytest.raises(cliente.FuenteCaida):
        cliente.descargar(FD, caduca=0)
    assert len(red.pedidas) == 3
    with pytest.raises(cliente.FuenteCaida, match="se vuelve a probar"):
        cliente.descargar(FD + "?otro", caduca=0)
    assert len(red.pedidas) == 3  # sin tocar la red
    luego = cliente.time.monotonic() + cliente.PAUSA_CAIDA_S + 1
    monkeypatch.setattr(cliente.time, "monotonic", lambda: luego)
    with pytest.raises(cliente.FuenteCaida):
        cliente.descargar(FD, caduca=0)
    assert len(red.pedidas) == 6


def test_los_demas_sitios_no_se_ven_afectados(red):
    def contestar(r):
        if r.url.host == "www.football-data.co.uk":
            raise httpx.ConnectError("refused", request=r)
        return httpx.Response(200, content=b"ok")

    red.contesta = staticmethod(contestar)
    with pytest.raises(cliente.FuenteCaida):
        cliente.descargar(FD, caduca=0)
    assert cliente.descargar(OTRO, caduca=0) == b"ok"


def test_un_error_del_servidor_se_reintenta_pero_no_lo_da_por_caido(red):
    red.contesta = staticmethod(lambda _r: httpx.Response(503))
    for _ in range(2):
        with pytest.raises(RuntimeError) as e:
            cliente.descargar(FD, caduca=0)
        assert not isinstance(e.value, cliente.FuenteCaida)
    assert len(red.pedidas) == 6


def test_sin_internet_aqui_no_se_culpa_al_sitio(red):
    def sin_dns(r):
        try:
            raise socket.gaierror(-3, "Temporary failure in name resolution")
        except socket.gaierror as e:
            raise httpx.ConnectError(str(e), request=r) from e

    red.contesta = staticmethod(sin_dns)
    for _ in range(2):
        with pytest.raises(cliente.FuenteCaida, match="Sin conexión a internet"):
            cliente.descargar(FD, caduca=0)
    assert len(red.pedidas) == 6  # cuando vuelva internet se prueba enseguida


@pytest.mark.parametrize("codigo", [401, 403])
def test_un_rechazo_no_se_reintenta(red, codigo):
    red.contesta = staticmethod(lambda _r: httpx.Response(codigo))
    with pytest.raises(cliente.FuenteBloqueada):
        cliente.descargar(FD, caduca=0)
    assert len(red.pedidas) == 1


def test_demasiadas_peticiones(red):
    red.contesta = staticmethod(lambda _r: httpx.Response(429))
    with pytest.raises(cliente.CupoAgotado):
        cliente.descargar(OTRO, caduca=0)


def test_una_pagina_de_mantenimiento_no_se_queda_guardada(red):
    paginas = [httpx.Response(200, text="<html>We will come back soon</html>"), httpx.Response(200, json={"ok": 1})]
    red.contesta = staticmethod(lambda _r: paginas.pop(0))
    with pytest.raises(cliente.FuenteCaida, match="mantenimiento"):
        cliente.json(OTRO, caduca=None)
    assert [cliente.json(OTRO, caduca=None) for _ in range(2)] == [{"ok": 1}] * 2
    assert len(red.pedidas) == 2


def test_la_cache_caduca(red, monkeypatch):
    red.contesta = staticmethod(lambda _r: httpx.Response(200, content=b"datos"))
    for caduca, pedidas in ((None, 1), (3600, 1), (0, 2)):
        cliente.descargar(FD, caduca=caduca)
        assert len(red.pedidas) == pedidas
    luego = cliente.time.time() + 3601
    monkeypatch.setattr(cliente.time, "time", lambda: luego)
    cliente.descargar(FD, caduca=3600)
    assert len(red.pedidas) == 3


def test_avisa_antes_de_cada_peticion_de_verdad_y_puede_frenarla(red):
    avisos = []
    ficha = cliente.antes_de_pedir.set(lambda: avisos.append(1))
    try:
        red.contesta = staticmethod(lambda _r: httpx.Response(200, content=b"x"))
        cliente.descargar(FD, caduca=None)
        cliente.descargar(FD, caduca=None)  # de la caché
        assert len(avisos) == 1
    finally:
        cliente.antes_de_pedir.reset(ficha)


@pytest.mark.parametrize("respuesta", [401, 404, 418, 429, 500, "corte", "html"])
def test_la_clave_de_bsd_nunca_sale_en_un_error(red, respuesta, caplog):
    def contestar(r):
        if respuesta == "corte":
            raise httpx.ReadError(f"fallo con {dict(r.headers)}", request=r)
        return httpx.Response(200, text="<html>") if respuesta == "html" else httpx.Response(respuesta, text=str(dict(r.headers)))

    red.contesta = staticmethod(contestar)
    with pytest.raises((RuntimeError, LookupError)) as e:
        cliente.json(OTRO, headers={"Authorization": "Token clave-secreta"}, caduca=0)
    assert "clave-secreta" not in str(e.value) + caplog.text


@pytest.mark.parametrize("estropeado", [b"", gzip.compress(b"ok" * 500)[:20], bytes(40)])
def test_un_archivo_estropeado_por_un_apagon_se_vuelve_a_pedir(red, estropeado):
    red.contesta = staticmethod(lambda r: httpx.Response(200, content=b"ok"))
    cliente.descargar(FD, caduca=None)
    cliente._archivo(FD, None).write_bytes(estropeado)
    assert cliente.descargar(FD, caduca=None) == b"ok" and len(red.pedidas) == 2
    assert cliente.descargar(FD, caduca=None) == b"ok" and len(red.pedidas) == 2  # y esta ya vale
