"""Lo que ms-carga-datos le pide al núcleo: guardar lo descargado, qué falta por bajar y entrenar. El gateway no deja pasar
`/interno`. Contrato en servicios/ms-carga-datos/README.md.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from apuestas.db.session import session_scope
from apuestas.ingest import lotes

rutas = APIRouter(prefix="/interno/carga")


@rutas.post("/lotes")
def recibir(lote: lotes.Lote) -> dict:
    """Guarda un lote entero o nada. Repetirlo no hace daño."""
    try:
        with session_scope() as s:
            filas = lotes.aplicar(s, lote)
    except ValidationError as exc:
        fallo = exc.errors()[0]
        raise HTTPException(400, f"Lote no válido en {'.'.join(map(str, fallo['loc']))}: {fallo['msg']}") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"rows": filas or 0, "repeated": filas is None}
