"""Autorizador JWT: comprueba la firma y la fecha del token, y dice de quién es."""

from dataclasses import dataclass

import jwt

from app.config import ajustes
from app.errores import ErrorGateway


@dataclass(frozen=True)
class Sesion:
    usuario_id: int
    usuario: str
    rol: str


def no_autorizado(detalle: str) -> ErrorGateway:
    return ErrorGateway(401, "NO_AUTORIZADO", detalle)


def leer_token(cabecera: str | None) -> Sesion:
    """Lee `Authorization: Bearer <token>`."""
    tipo, _, token = (cabecera or "").partition(" ")
    if tipo != "Bearer" or not token:
        raise no_autorizado("Inicia sesión.")
    try:
        # El algoritmo se fija aquí: si se creyera el que dice el token, bastaría con «none» para entrar sin firma
        datos = jwt.decode(token, ajustes.jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub", "usuario", "rol"]})
        return Sesion(int(datos["sub"]), str(datos["usuario"]), str(datos["rol"]))
    except jwt.ExpiredSignatureError as e:
        raise no_autorizado("Tu sesión venció. Vuelve a entrar.") from e
    except (jwt.InvalidTokenError, ValueError) as e:
        raise no_autorizado("La sesión no es válida. Vuelve a entrar.") from e
