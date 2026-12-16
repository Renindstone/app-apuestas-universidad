"""ms-usuarios: cuentas, contraseñas, sesiones y permisos. El contrato está en README.md."""

import hmac
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import errores, eureka, usuarios
from app.config import ajustes
from app.modelos import ADMIN, Base, Sesion, Usuario, motor
from app.seguridad import DURACION_S, crear_token, hash_clave

log = logging.getLogger("uvicorn.error")
PUERTO = 8081


def crear_admin() -> None:
    """Crea la cuenta «admin» la primera vez. Después, cambiar ADMIN_CLAVE no cambia su contraseña."""
    with Sesion.begin() as s:
        if s.scalar(select(Usuario.id).where(func.lower(Usuario.nombre_usuario) == usuarios.NOMBRE_ADMIN)):
            return
        try:
            clave = usuarios.validar_clave(ajustes.admin_clave)
        except ValueError as e:
            log.warning("No se creó el usuario admin. ADMIN_CLAVE: %s", e)
            return
        s.add(Usuario(nombre_usuario=usuarios.NOMBRE_ADMIN, correo="admin@localhost", clave_hash=hash_clave(clave), rol=ADMIN))
        log.info("Usuario admin creado")


@asynccontextmanager
async def arranque(_: FastAPI):
    Base.metadata.create_all(motor)  # shortcut: solo crea lo que falta; con cambios de columnas hará falta Alembic
    crear_admin()
    async with eureka.registrado(ajustes.eureka_url, "MS-USUARIOS", PUERTO):
        yield


app = FastAPI(title="ms-usuarios", version="1.0.0", lifespan=arranque,
              description="Registro, login con JWT, perfil, banca y administración de cuentas.")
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


Bd = Annotated[Session, Depends(sesion_bd)]


def resumen(u: Usuario) -> dict:
    return {"id": u.id, "nombre_usuario": u.nombre_usuario, "rol": u.rol}


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/auth/registro", status_code=201)
def registro(datos: usuarios.RegistroEntrada, s: Bd) -> dict:
    return resumen(usuarios.registrar(s, datos))


@app.post("/auth/login")
def login(datos: usuarios.LoginEntrada, s: Bd) -> dict:
    u = usuarios.entrar(s, datos.nombre_usuario, datos.clave)
    return {"token": crear_token(u), "expira_en": DURACION_S, "usuario": resumen(u)}
