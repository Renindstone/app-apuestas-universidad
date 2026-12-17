"""El cliente de los escudos. Un host que no acepta conexiones se da por caído un rato: las demás descargas no esperan sus reintentos."""

import gzip

import httpx
import pytest

from apuestas.ingest import http


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda s: None)  # sin esperas entre reintentos

    def build(handler):
        calls = []

        def counting(request):
            calls.append(request.url.host)
            return handler(request)

        c = http.PoliteClient(min_interval=0, cache_dir=tmp_path)
        c._client = httpx.Client(transport=httpx.MockTransport(counting))
        return c, calls

    return build


def down(request):
    raise httpx.ConnectTimeout("timed out", request=request)


def test_host_that_does_not_connect_is_skipped_until_the_pause_ends(make_client, monkeypatch):
    c, calls = make_client(down)
    with pytest.raises(http.SourceUnavailable):
        c.get_bytes("https://www.football-data.co.uk/mmz4281/2627/E0.csv", ttl=0)
    assert len(calls) == 3  # los tres reintentos de siempre

    # El siguiente archivo del mismo host falla al momento, sin tocar la red
    with pytest.raises(http.SourceUnavailable, match="se vuelve a probar"):
        c.get_bytes("https://www.football-data.co.uk/mmz4281/2627/D1.csv", ttl=0)
    assert len(calls) == 3

    # Pasada la pausa, se vuelve a probar
    now = http.time.monotonic()
    monkeypatch.setattr(http.time, "monotonic", lambda: now + http.HOST_DOWN_PAUSE + 1)
    with pytest.raises(http.SourceUnavailable):
        c.get_bytes("https://www.football-data.co.uk/mmz4281/2627/SP1.csv", ttl=0)
    assert len(calls) == 6


def test_other_hosts_are_not_affected(make_client):
    def handler(request):
        if request.url.host == "www.football-data.co.uk":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, content=b"ok")

    c, _ = make_client(handler)
    with pytest.raises(http.SourceUnavailable):
        c.get_bytes("https://www.football-data.co.uk/fixtures.csv", ttl=0)
    assert c.get_bytes("https://www.fotmob.com/api/leagues", ttl=0) == b"ok"


def test_slow_server_errors_do_not_mark_the_host_down(make_client):
    c, calls = make_client(lambda request: httpx.Response(503))
    with pytest.raises(RuntimeError) as err:
        c.get_bytes("https://understat.com/league/EPL", ttl=0)
    assert not isinstance(err.value, http.SourceUnavailable)
    with pytest.raises(RuntimeError):
        c.get_bytes("https://understat.com/league/EPL", ttl=0)
    assert len(calls) == 6  # se reintenta en cada descarga: conecta, solo responde mal


def test_no_internet_here_does_not_mark_the_host_down(make_client):
    """«Temporary failure in name resolution»: falla la red de este equipo, no el host (23-10-2026, al encender)."""
    import socket

    def no_dns(request):
        try:
            raise socket.gaierror(-3, "Temporary failure in name resolution")
        except socket.gaierror as exc:
            raise httpx.ConnectError(str(exc), request=request) from exc

    c, calls = make_client(no_dns)
    with pytest.raises(http.SourceUnavailable, match="sin conexión a internet"):
        c.get_bytes("https://www.fotmob.com/api/leagues", ttl=0)
    with pytest.raises(http.SourceUnavailable, match="sin conexión a internet"):
        c.get_bytes("https://www.fotmob.com/api/leagues", ttl=0)
    assert len(calls) == 6  # cuando vuelva internet se probará enseguida, sin pausa de 30 minutos


@pytest.mark.parametrize("damaged", [b"", gzip.compress(b"ok" * 500)[:20], bytes(40)])
def test_a_file_damaged_by_a_power_cut_is_downloaded_again(make_client, damaged):
    c, calls = make_client(lambda request: httpx.Response(200, content=b"ok"))
    url = "https://sports.bzzoiro.com/img/team/1/"
    c.get_bytes(url, ttl=None)
    c._cache_path(url, None, None).write_bytes(damaged)
    assert c.get_bytes(url, ttl=None) == b"ok" and len(calls) == 2
    assert c.get_bytes(url, ttl=None) == b"ok" and len(calls) == 2  # y este ya vale
