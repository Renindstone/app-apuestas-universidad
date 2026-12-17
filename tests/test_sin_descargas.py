"""El núcleo ya no descarga datos: los trae ms-carga-datos. Solo sale a internet a por los escudos, que son públicos."""

import re
from pathlib import Path

import apuestas
from apuestas.api import app as api
from apuestas.config import Settings
from apuestas.db import models as m

CODIGO = Path(apuestas.__file__).parent


def test_el_nucleo_no_descarga():
    assert not [r for r in api.app.openapi()["paths"] if "sync" in r]
    assert "ingestion_run" not in m.Base.metadata.tables
    sitios = {d for f in CODIGO.rglob("*.py") for d in re.findall(r"https?://[\w.-]+/[^\"'\s)]*", f.read_text("utf-8"))}
    assert sitios == {"https://sports.bzzoiro.com/img/team/{}/"}
    assert [f.name for f in CODIGO.rglob("*.py") if "ingest.http import" in f.read_text("utf-8")] == ["queries.py"]


def test_el_nucleo_no_sabe_de_claves_de_las_fuentes():
    assert not [c for c in Settings.model_fields if c.startswith(("bsd", "fotmob", "oddspapi"))]
