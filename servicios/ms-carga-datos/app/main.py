"""ms-carga-datos: descarga resultados, calendario, cuotas y alineaciones, y se los entrega al núcleo. Contrato en README.md."""

import asyncio
import contextlib
import hmac
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request
from sqlalchemy.orm import Session

from app import errores, eureka, servicios, sincronizacion, tareas
from app.config import ajustes
from app.modelos import Base, Sesion, motor

log = logging.getLogger("uvicorn.error")
PUERTO = 8082


@asynccontextmanager
async def arranque(_: FastAPI):
    Base.metadata.create_all(motor)  # shortcut: solo crea lo que falta; con cambios de columnas hará falta Alembic
    seguir = asyncio.create_task(servicios.seguir(ajustes.eureka_url)) if ajustes.eureka_url else None
    horario = tareas.programar()
    horario.start()
    async with eureka.registrado(ajustes.eureka_url, "MS-CARGA-DATOS", PUERTO):
        yield
    horario.shutdown(wait=False)
    if seguir:
        seguir.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await seguir


app = FastAPI(title="ms-carga-datos", version="1.0.0", lifespan=arranque,
              description="Descarga de football-data y BSD, y entrega por lotes al núcleo. Solo ADMIN.")
errores.instalar(app)


@app.middleware("http")
async def solo_interno(request: Request, call_next):
    """Solo atiende al gateway y a los otros servicios. /health lo consulta Docker; /docs es el Swagger."""
    recibida = request.headers.get("x-clave-interna", "")
    if request.url.path not in ("/health", "/docs", "/openapi.json") and not hmac.compare_digest(
            recibida.encode(), ajustes.clave_interna.encode()):
        return errores.respuesta(403, "NO_INTERNO", "Este servicio solo atiende al gateway.")
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001 - sin esto la conexión se corta y falla también la petición de quien venga detrás
        log.exception("Fallo en %s %s", request.method, request.url.path)
        return errores.respuesta(500, "ERROR_INTERNO", "Algo falló en el servidor. Vuelve a probar en un momento.")


def sesion_bd() -> Iterator[Session]:
    with Sesion() as s:
        yield s


def admin_actual(x_usuario_id: Annotated[str, Header()] = "", x_usuario_rol: Annotated[str, Header()] = "") -> int:
    """Quién es lo dice el gateway en las cabeceras. Aquí solo entra el administrador."""
    if not x_usuario_id.isdigit():
        raise errores.ErrorApi(401, "NO_AUTORIZADO", "Inicia sesión.")
    if x_usuario_rol != "ADMIN":
        raise errores.ErrorApi(403, "SIN_PERMISO", "Solo el administrador puede hacer esto.")
    return int(x_usuario_id)


def idioma_panel(accept_language: Annotated[str, Header()] = "") -> str:
    return "en" if accept_language.strip().lower().startswith("en") else "es"


Bd = Annotated[Session, Depends(sesion_bd)]
Admin = Annotated[int, Depends(admin_actual)]
Idioma = Annotated[str, Depends(idioma_panel)]


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/estado")
def estado(_: Admin, s: Bd) -> dict:
    return sincronizacion.estado(s)


@app.get("/ejecuciones")
def ejecuciones(_: Admin, s: Bd, pagina: Annotated[int, Query(ge=1, le=100_000)] = 1) -> dict:
    return sincronizacion.ejecuciones(s, pagina)


@app.post("/sincronizaciones", status_code=202)
def sincronizar(_: Admin, s: Bd, idioma: Idioma) -> dict:
    return sincronizacion.empezar(s, idioma)


@app.get("/sincronizaciones/actual")
def sincronizacion_actual(_: Admin, s: Bd, idioma: Idioma) -> dict:
    return sincronizacion.actual(s, idioma)
