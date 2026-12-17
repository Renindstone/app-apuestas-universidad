"""Descargas educadas: ritmo, caché en disco y reintentos.

- Deja 1,5 segundos como mínimo entre dos peticiones al mismo sitio.
- Guarda las respuestas para no repetirlas: lo de un partido terminado no cambia, así que vale para siempre.
- Reintenta los fallos pasajeros. A un sitio que no conecta no le vuelve a preguntar en 30 minutos.
- Si una fuente rechaza la petición (401, 403), se para: no se esquivan protecciones.
"""

import gzip
import hashlib
import json as _json
import logging
import socket
import threading
import time
import zlib
from collections.abc import Callable
from contextvars import ContextVar
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import ajustes

log = logging.getLogger("uvicorn.error")
RITMO_S = 1.5
PAUSA_CAIDA_S = 1800
INTENTOS = 3
NAVEGADOR = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"

red = httpx.Client(headers={"User-Agent": NAVEGADOR, "Accept": "application/json, text/plain, */*"},
                   timeout=httpx.Timeout(30, connect=15), follow_redirects=True)
# Se llama justo antes de cada petición de verdad; lo que sale de la caché no cuenta. Así se lleva el cupo (descargas.py)
antes_de_pedir: ContextVar[Callable[[], None]] = ContextVar("antes_de_pedir", default=lambda: None)

_ultima: dict[str, float] = {}
_caida_hasta: dict[str, float] = {}
_turno = threading.Lock()


class FuenteBloqueada(RuntimeError):
    """La fuente rechazó la petición. No se reintenta."""


class FuenteCaida(RuntimeError):
    """No conecta, o no hay internet aquí."""


class CupoAgotado(RuntimeError):
    """Se gastaron las peticiones de hoy."""


class NoExiste(LookupError):
    """La fuente no tiene ese dato (404)."""


def _archivo(url: str, params: dict | None) -> Path:
    clave = hashlib.sha256(_json.dumps([url, sorted((params or {}).items())]).encode()).hexdigest()
    return ajustes.carpeta / "cache" / urlparse(url).netloc.replace(":", "_") / clave[:2] / f"{clave}.gz"


def _de_cache(archivo: Path, caduca: float | None) -> bytes | None:
    if caduca == 0 or not archivo.exists() or (caduca is not None and time.time() - archivo.stat().st_mtime > caduca):
        return None
    try:
        return gzip.decompress(archivo.read_bytes()) or None
    except (OSError, EOFError, zlib.error):  # un apagón puede dejarlo vacío o a medias: se vuelve a pedir
        return None


def _a_cache(archivo: Path, contenido: bytes) -> None:
    archivo.parent.mkdir(parents=True, exist_ok=True)
    temporal = archivo.with_suffix(".tmp")
    temporal.write_bytes(gzip.compress(contenido))
    temporal.replace(archivo)


def _esperar_turno(sitio: str) -> None:
    with _turno:
        time.sleep(max(0.0, _ultima.get(sitio, 0) + RITMO_S - time.monotonic()))
        _ultima[sitio] = time.monotonic()


def _sin_dns(e: BaseException | None) -> bool:
    """El nombre no se resuelve: falla internet aquí, no el sitio."""
    while e is not None:
        if isinstance(e, socket.gaierror):
            return True
        e = e.__cause__ or e.__context__
    return False


def descargar(url: str, *, params: dict | None = None, headers: dict | None = None, caduca: float | None) -> bytes:
    """`caduca`: segundos que vale lo guardado; None, para siempre; 0, siempre se descarga."""
    archivo, sitio = _archivo(url, params), urlparse(url).netloc
    if (guardado := _de_cache(archivo, caduca)) is not None:
        return guardado
    if (falta := _caida_hasta.get(sitio, 0) - time.monotonic()) > 0:
        raise FuenteCaida(f"{sitio} no responde; se vuelve a probar en {max(1, round(falta / 60))} min")
    fallo: Exception | None = None
    for intento in range(INTENTOS):
        _esperar_turno(sitio)
        antes_de_pedir.get()()
        try:
            r = red.get(url, params=params, headers=headers)
        except httpx.TransportError as e:
            fallo = e
            time.sleep(2 ** intento * 2)
            continue
        if r.status_code in (401, 403):
            raise FuenteBloqueada(f"{sitio} respondió {r.status_code}")
        if r.status_code == 404:
            raise NoExiste(urlparse(url).path)
        if r.status_code == 429 or r.status_code >= 500:
            fallo = CupoAgotado(f"{sitio} pide parar: demasiadas peticiones") if r.status_code == 429 else RuntimeError(f"{sitio} respondió {r.status_code}")
            time.sleep(2 ** intento * 5)
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"{sitio} respondió {r.status_code} para {urlparse(url).path}")
        _a_cache(archivo, r.content)
        _caida_hasta.pop(sitio, None)
        return r.content
    if isinstance(fallo, CupoAgotado):
        raise fallo
    if _sin_dns(fallo):
        raise FuenteCaida(f"Sin conexión a internet: no se pudo resolver {sitio}")
    if isinstance(fallo, (httpx.ConnectError, httpx.ConnectTimeout)):
        _caida_hasta[sitio] = time.monotonic() + PAUSA_CAIDA_S
        raise FuenteCaida(f"{sitio} no responde")
    raise RuntimeError(f"No se pudo descargar de {sitio}: {type(fallo).__name__ if isinstance(fallo, httpx.HTTPError) else fallo}")


def json(url: str, *, params: dict | None = None, headers: dict | None = None, caduca: float | None) -> Any:
    contenido = descargar(url, params=params, headers=headers, caduca=caduca)
    try:
        return _json.loads(contenido)
    except ValueError as e:
        raise sin_datos(url, params) from e


def sin_datos(url: str, params: dict | None = None) -> FuenteCaida:
    """Una página de mantenimiento no puede quedarse guardada: con caduca=None sería para siempre."""
    _archivo(url, params).unlink(missing_ok=True)
    return FuenteCaida(f"{urlparse(url).netloc} no devolvió datos (¿está en mantenimiento?)")
