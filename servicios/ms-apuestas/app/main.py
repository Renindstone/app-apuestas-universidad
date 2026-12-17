"""ms-apuestas: la apuesta del día, las apuestas de cada usuario y su rendimiento. El contrato está en README.md."""

import asyncio
import contextlib
import hmac
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request
from sqlalchemy.orm import Session

from app import errores, eureka, recomendaciones, servicios
from app.config import ajustes
from app.modelos import Base, Sesion, motor

PUERTO = 8083


@asynccontextmanager
async def arranque(_: FastAPI):
    Base.metadata.create_all(motor)  # shortcut: solo crea lo que falta; con cambios de columnas hará falta Alembic
    seguir = asyncio.create_task(servicios.seguir(ajustes.eureka_url)) if ajustes.eureka_url else None
    async with eureka.registrado(ajustes.eureka_url, "MS-APUESTAS", PUERTO):
        yield
    if seguir:
        seguir.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await seguir


app = FastAPI(title="ms-apuestas", version="1.0.0", lifespan=arranque,
              description="Apuesta del día, apuestas de cada usuario, liquidación y rendimiento.")
errores.instalar(app)


@app.middleware("http")
async def solo_interno(request: Request, call_next):
    """Solo atiende al gateway y a los otros servicios. /health lo consulta Docker; /docs es el Swagger."""
    recibida = request.headers.get("x-clave-interna", "")
    if request.url.path not in ("/health", "/docs", "/openapi.json") and not hmac.compare_digest(
            recibida.encode(), ajustes.clave_interna.encode()):
        return errores.respuesta(403, "NO_INTERNO", "Este servicio solo atiende al gateway.")
    return await call_next(request)


def sesion_bd() -> Iterator[Session]:
    with Sesion() as s:
        yield s


def usuario_actual(x_usuario_id: Annotated[str, Header()] = "") -> int:
    """Quién es: lo dice el gateway en la cabecera, nunca el cuerpo de la petición."""
    if not x_usuario_id.isdigit():
        raise errores.ErrorApi(401, "NO_AUTORIZADO", "Inicia sesión.")
    return int(x_usuario_id)


def idioma_panel(accept_language: Annotated[str, Header()] = "") -> str:
    return "en" if accept_language.strip().lower().startswith("en") else "es"


Bd = Annotated[Session, Depends(sesion_bd)]
Yo = Annotated[int, Depends(usuario_actual)]
Idioma = Annotated[str, Depends(idioma_panel)]
Dias = Annotated[int, Query(ge=1, le=3650)]


@app.get("/health")
def health() -> dict:
    return {"ok": True}


# --------------------------------------------------------------------------- la apuesta del día


@app.get("/del-dia")
def del_dia(_: Yo, s: Bd, idioma: Idioma, dia: date | None = None) -> dict:
    return recomendaciones.del_dia(s, dia, idioma)


@app.get("/contador")
def contador(_: Yo, s: Bd) -> dict:
    return recomendaciones.contador(s)


@app.get("/historial")
def historial(_: Yo, s: Bd, dias: Dias = 60) -> dict:
    return recomendaciones.historial(s, dias)


@app.get("/corte")
def corte(_: Yo, s: Bd, idioma: Idioma, dias: Dias = 60) -> dict:
    return recomendaciones.corte(s, dias, idioma)


@app.get("/recomendaciones/{id}/fallo")
def por_que_fallo(id: int, _: Yo, s: Bd, idioma: Idioma) -> dict:
    return recomendaciones.por_que_fallo(s, id, idioma)
