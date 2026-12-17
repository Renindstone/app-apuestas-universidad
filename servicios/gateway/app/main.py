"""API gateway: la única puerta del sistema. Autoriza, busca el servicio en Eureka y reenvía. Contrato en README.md."""

import asyncio
import contextlib
from contextlib import asynccontextmanager
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import cuentas, eureka
from app.autorizador import Sesion, leer_token
from app.config import ajustes
from app.errores import ErrorGateway
from app.registro import Registro
from app.rutas import USUARIOS, resolver

PUERTO = 8080
ESPERA = httpx.Timeout(30, connect=2)
# Solo pasan estas cabeceras. Las de identidad las pone siempre el gateway: las que mande el cliente se pierden aquí
DEL_CLIENTE = ("accept", "accept-language", "content-type")
NO_VUELVEN = {"connection", "content-encoding", "content-length", "keep-alive", "transfer-encoding", "server", "date"}

registro = Registro()
cliente = httpx.AsyncClient(timeout=ESPERA)


@asynccontextmanager
async def arranque(_: FastAPI):
    url = ajustes.eureka_url
    tarea = asyncio.create_task(registro.seguir(url, cliente)) if url else None
    async with eureka.registrado(url, "GATEWAY", PUERTO):
        yield
    if tarea:
        tarea.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarea


app = FastAPI(title="API Gateway", version="1.0.0", lifespan=arranque, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[ajustes.panel_url], allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type", "Accept-Language"])


async def enviar(servicio: str, metodo: str, ruta: str, **datos) -> httpx.Response:
    """Manda la petición a una copia del servicio. Si no conecta, un GET prueba con otra; lo demás no se repite, para no
    registrar algo dos veces."""
    for _ in range(min(2, registro.conocidas(servicio)) if metodo == "GET" else 1):
        base = registro.direccion(servicio)
        if base is None:
            break
        try:
            return await cliente.request(metodo, base + quote(ruta), **datos)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            continue
        except httpx.HTTPError as e:
            raise ErrorGateway(503, "SERVICIO_NO_DISPONIBLE", f"{servicio} no terminó de responder.") from e
    raise ErrorGateway(503, "SERVICIO_NO_DISPONIBLE", f"{servicio} no está disponible ahora. Vuelve a probar en un momento.")


async def pedir_cuenta(usuario_id: int) -> dict | None:
    try:
        r = await enviar(USUARIOS, "GET", f"/interno/usuarios/{usuario_id}", headers={"X-Clave-Interna": ajustes.clave_interna})
    except ErrorGateway:
        return None
    if r.status_code == 404:
        return cuentas.NO_EXISTE
    return r.json() if r.status_code == 200 else None


async def autorizar(acceso: str, cabecera: str | None) -> Sesion | None:
    if acceso == "publico":
        return None
    sesion = await cuentas.vigente(leer_token(cabecera), pedir_cuenta)
    if acceso == "admin" and sesion.rol != "ADMIN":
        raise ErrorGateway(403, "SIN_PERMISO", "Solo el administrador puede hacer esto.")
    return sesion


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.get("/api/estado")
async def estado() -> list[dict]:
    """Cuántas copias de cada servicio hay encendidas."""
    return [{"servicio": s, "copias": n} for s, n in registro.copias().items()]


@app.api_route("/{_:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def reenviar(peticion: Request) -> Response:
    try:
        # raw_path: la ruta tal como llegó, sin decodificar; de eso se encarga `resolver`
        destino = resolver(peticion.method, peticion.scope["raw_path"].decode("latin-1").partition("?")[0])
        sesion = await autorizar(destino.acceso, peticion.headers.get("authorization"))
        cabeceras = {k: v for k in DEL_CLIENTE if (v := peticion.headers.get(k))} | {"X-Clave-Interna": ajustes.clave_interna}
        if sesion:
            cabeceras |= {"X-Usuario-Id": str(sesion.usuario_id), "X-Usuario-Rol": sesion.rol}
        r = await enviar(destino.servicio, peticion.method, destino.ruta, params=peticion.url.query.encode(),
                         content=await peticion.body(), headers=cabeceras)
    except ErrorGateway as e:
        return e.respuesta()
    return Response(r.content, r.status_code, {k: v for k, v in r.headers.items() if k.lower() not in NO_VUELVEN})
