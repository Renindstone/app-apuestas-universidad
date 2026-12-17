"""Qué ruta va a qué servicio y quién puede usarla. Lo que no está en la tabla no existe para el exterior."""

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote

from app.errores import ErrorGateway

Acceso = Literal["publico", "sesion", "admin"]


@dataclass(frozen=True)
class Destino:
    servicio: str
    ruta: str
    acceso: Acceso


USUARIOS, APUESTAS, CARGA, NUCLEO = "MS-USUARIOS", "MS-APUESTAS", "MS-CARGA-DATOS", "NUCLEO"

# (métodos, ruta pública, servicio, acceso). El paréntesis es la ruta que recibe el servicio. Gana la primera que encaja
TABLA: list[tuple[str, str, str, Acceso]] = [
    ("POST", r"/api/usuarios(/auth/registro|/auth/login)", USUARIOS, "publico"),
    ("GET PUT", r"/api/usuarios(/me)", USUARIOS, "sesion"),
    ("PUT", r"/api/usuarios(/me/clave|/me/banca)", USUARIOS, "sesion"),
    ("GET", r"/api/usuarios(/?)", USUARIOS, "admin"),
    ("PATCH", r"/api/usuarios(/\d+)", USUARIOS, "admin"),
    ("GET", r"/api/apuestas(/(?:del-dia|historial|contador|corte|rendimiento|recomendaciones/\d+/fallo))", APUESTAS, "sesion"),
    ("GET POST", r"/api/apuestas(/mias)", APUESTAS, "sesion"),
    ("POST", r"/api/apuestas(/mias/combinadas)", APUESTAS, "sesion"),
    ("GET", r"/api/carga(/(?:estado|ejecuciones|sincronizaciones/actual))", CARGA, "admin"),
    ("POST", r"/api/carga(/sincronizaciones)", CARGA, "admin"),
    # El escudo es público: una imagen no puede mandar el token
    ("GET", r"/api/futbol(/teams/\d+/logo)", NUCLEO, "publico"),
    ("POST", r"/api/futbol(/absences)", NUCLEO, "admin"),
    ("GET", r"/api/futbol(/status)", NUCLEO, "admin"),
    ("GET", r"/api/futbol(/(?:matches|compare|week|radar))", NUCLEO, "sesion"),
    ("GET", r"/api/futbol(/(?:matches|teams|referees|players)/.+)", NUCLEO, "sesion"),
    ("POST", r"/api/futbol(/(?:odds/evaluate|combos/evaluate))", NUCLEO, "sesion"),
]


def _limpia(ruta: str) -> str:
    """La ruta ya decodificada. Se decodifica hasta que no cambie: "%2569nterno" es "interno" escrito dos veces."""
    while (otra := unquote(ruta)) != ruta:
        ruta = otra
    return ruta


def resolver(metodo: str, ruta: str) -> Destino:
    limpia = _limpia(ruta)
    if "interno" in limpia.lower().replace("\\", "/").split("/"):
        raise ErrorGateway(403, "RUTA_INTERNA", "Esa ruta es solo para los servicios.")
    if not any(raro in limpia for raro in ("..", "//", "\\")) and limpia.isprintable():
        for metodos, patron, servicio, acceso in TABLA:
            if metodo in metodos.split() and (m := re.fullmatch(patron, limpia)):
                return Destino(servicio, m[1] or "/", acceso)
    raise ErrorGateway(404, "RUTA_NO_ENCONTRADA", "Esa ruta no existe.")
