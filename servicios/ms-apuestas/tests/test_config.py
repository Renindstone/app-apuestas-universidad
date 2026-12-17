"""Los ajustes: si falta una variable, se dice cuál sin enseñar las demás."""

import pytest
from app.config import Ajustes
from pydantic import ValidationError


def test_si_falta_una_variable_el_error_no_ensena_las_claves(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError) as fallo:
        Ajustes()
    assert "database_url" in str(fallo.value) and "input_value" not in str(fallo.value)
