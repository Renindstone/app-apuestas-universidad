"""Lo que ms-apuestas le pide al núcleo: cuotas evaluadas, evaluaciones y resultados. El gateway no deja pasar `/interno`.

El núcleo calcula; elegir, guardar y hacer las cuentas es de ms-apuestas. Contrato en servicios/ms-apuestas/README.md.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException

from apuestas.db.session import session_scope  # noqa: F401
from apuestas.services import picks

rutas = APIRouter(prefix="/interno")

SIN_MODELO = "Modelos no entrenados todavía (apuestas train)"


@rutas.get("/candidatas")
def candidatas(dia: date) -> dict:
    """Los partidos del día y todas las cuotas con valor, sin elegir ninguna."""
    try:
        return picks.candidates(dia)
    except FileNotFoundError as exc:
        raise HTTPException(503, SIN_MODELO) from exc
