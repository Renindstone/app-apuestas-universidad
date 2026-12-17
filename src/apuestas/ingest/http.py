"""Descarga de los escudos, lo único que el núcleo busca en internet. Lo demás lo trae ms-carga-datos.

- Respeta un intervalo mínimo entre peticiones al mismo sitio y guarda en disco lo que ya bajó.
- Reintenta con espera creciente ante errores temporales. Si un sitio no acepta la conexión, se da por caído durante
  `HOST_DOWN_PAUSE` en vez de esperar los reintentos de cada escudo.
- No intenta saltarse protecciones: si el sitio dice que no (401 o 403), se deja.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import socket
import threading
import time
import zlib
from pathlib import Path
from urllib.parse import urlparse

import httpx

from apuestas.config import get_settings

log = logging.getLogger(__name__)


class SourceBlocked(RuntimeError):
    """La fuente rechazó la petición (403/401). No se reintenta."""


class SourceUnavailable(RuntimeError):
    """El host no acepta conexiones (caído o inalcanzable). Se vuelve a probar pasada la pausa."""


# Tras agotar los reintentos sin poder conectar, ese sitio no se vuelve a probar en 30 minutos
HOST_DOWN_PAUSE = 1800.0


def _dns_failure(exc: BaseException | None) -> bool:
    """El nombre no se resuelve: sin internet en este equipo (o el dominio no existe), no es el host el que falla."""
    while exc is not None:
        if isinstance(exc, socket.gaierror):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


class PoliteClient:
    def __init__(self, min_interval: float | None = None, cache_dir: Path | None = None):
        settings = get_settings()
        self.min_interval = settings.http_min_interval if min_interval is None else min_interval
        self.cache_dir = cache_dir or settings.cache_dir / "http"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._last_call: dict[str, float] = {}
        self._down_until: dict[str, float] = {}  # host -> time.monotonic() hasta el que se da por caído
        self._lock = threading.Lock()
        self._client = httpx.Client(
            headers={"User-Agent": settings.http_user_agent, "Accept": "application/json, text/plain, */*"},
            timeout=httpx.Timeout(30.0, connect=15.0),
            follow_redirects=True,
        )

    # ------------------------------------------------------------------ caché
    def _cache_path(self, url: str, params: dict | None, headers: dict | None) -> Path:
        key = json.dumps([url, sorted((params or {}).items()), sorted((headers or {}).items())])
        digest = hashlib.sha256(key.encode()).hexdigest()
        host = urlparse(url).netloc.replace(":", "_")
        return self.cache_dir / host / digest[:2] / f"{digest}.gz"

    def _read_cache(self, path: Path, ttl: float | None) -> bytes | None:
        if not path.exists():
            return None
        if ttl is not None and time.time() - path.stat().st_mtime > ttl:
            return None
        try:
            return gzip.decompress(path.read_bytes()) or None
        except (OSError, EOFError, zlib.error):  # un apagón puede dejarlo vacío o a medias: se vuelve a pedir
            return None

    def _write_cache(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(content))
        tmp.replace(path)

    # ------------------------------------------------------------------ red
    def _throttle(self, host: str) -> None:
        with self._lock:
            wait = self._last_call.get(host, 0) + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last_call[host] = time.monotonic()

    def get_bytes(
        self,
        url: str,
        params: dict | None = None,
        headers: dict | None = None,
        ttl: float | None = 3600,
        retries: int = 3,
    ) -> bytes:
        """Descarga con caché. `ttl=None` = cachear para siempre; `ttl=0` = siempre descargar."""
        path = self._cache_path(url, params, headers)
        if ttl != 0:
            cached = self._read_cache(path, ttl)
            if cached is not None:
                return cached

        host = urlparse(url).netloc
        down_until = self._down_until.get(host)
        if down_until is not None and time.monotonic() < down_until:
            minutes = max(1, round((down_until - time.monotonic()) / 60))
            raise SourceUnavailable(f"{host} no responde; se vuelve a probar en {minutes} min")
        last_exc: Exception | None = None
        for attempt in range(retries):
            self._throttle(host)
            try:
                resp = self._client.get(url, params=params, headers=headers)
            except httpx.TransportError as exc:
                last_exc = exc
                time.sleep(2**attempt * 2)
                continue
            if resp.status_code in (401, 403):
                raise SourceBlocked(f"{host} respondió {resp.status_code} para {url}")
            if resp.status_code == 404:
                raise FileNotFoundError(url)
            if resp.status_code == 429 or resp.status_code >= 500:
                last_exc = httpx.HTTPStatusError(f"HTTP {resp.status_code}", request=resp.request, response=resp)
                time.sleep(2**attempt * 5)
                continue
            if resp.status_code >= 400:
                raise RuntimeError(f"{host} respondió {resp.status_code} para {urlparse(url).path}: "
                                   f"{resp.text[:300]}")
            self._write_cache(path, resp.content)
            self._down_until.pop(host, None)
            return resp.content
        if _dns_failure(last_exc):
            # Sin red local no se da el host por caído: si no, al volver internet se saltaría 30 minutos más
            raise SourceUnavailable(f"sin conexión a internet: no se pudo resolver {host}")
        if isinstance(last_exc, (httpx.ConnectError, httpx.ConnectTimeout)):
            self._down_until[host] = time.monotonic() + HOST_DOWN_PAUSE
            log.warning("%s no acepta conexiones; se salta durante %d min", host, HOST_DOWN_PAUSE // 60)
            raise SourceUnavailable(f"{host} no responde (sin conexión): {last_exc}")
        raise RuntimeError(f"No se pudo descargar {url}: {last_exc}")


_client: PoliteClient | None = None


def client() -> PoliteClient:
    global _client
    if _client is None:
        _client = PoliteClient()
    return _client
