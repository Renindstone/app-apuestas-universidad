import pytest

from apuestas.ingest import http


@pytest.fixture(autouse=True)
def sin_internet(monkeypatch):
    """Ninguna prueba sale a internet. La que necesita el cliente de los escudos lo simula."""

    def blocked():
        raise RuntimeError("Una prueba intentó salir a internet; simula `apuestas.ingest.http.client`")

    monkeypatch.setattr(http, "client", blocked)
