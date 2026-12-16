"""Contraseñas (bcrypt) y tokens de sesión (JWT firmado con HS256)."""

import time

import bcrypt
import jwt

from app.config import ajustes
from app.modelos import Usuario

DURACION_S = 8 * 3600
MAX_BYTES = 72  # bcrypt no mira más allá


def hash_clave(clave: str) -> str:
    return bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode()


def clave_correcta(clave: str, hash_: str) -> bool:
    datos = clave.encode()
    # Una clave demasiado larga no puede ser la buena, pero se compara igual para tardar lo mismo
    return bcrypt.checkpw(datos[:MAX_BYTES].replace(b"\0", b"?"), hash_.encode()) and len(datos) <= MAX_BYTES and b"\0" not in datos


def crear_token(u: Usuario) -> str:
    ahora = int(time.time())
    return jwt.encode({"sub": str(u.id), "usuario": u.nombre_usuario, "rol": u.rol, "iat": ahora, "exp": ahora + DURACION_S},
                      ajustes.jwt_secret, algorithm="HS256")
