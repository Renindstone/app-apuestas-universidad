"""Las reglas de las cuentas."""

import re
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ValidationInfo, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errores import ErrorApi
from app.modelos import Usuario
from app.seguridad import MAX_BYTES, clave_correcta, hash_clave

NOMBRE = re.compile(r"[A-Za-z0-9.-]{3,30}")
CORREO = re.compile(r"[^@\s\x00-\x1f]+@[^@\s\x00-\x1f]+\.[^@\s\x00-\x1f]{2,}")
NOMBRE_ADMIN = "admin"  # lo crea el servicio al arrancar: nadie puede registrarlo
MAX_FALLOS = 5
ESPERA = timedelta(minutes=15)
# Si el usuario no existe se compara contra este: la respuesta tarda lo mismo y no revela qué cuentas hay
HASH_FALSO = hash_clave("una clave que nadie tiene")


def ahora() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------- lo que se acepta


def validar_correo(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 100 or not CORREO.fullmatch(v):
        raise ValueError("Escribe un correo válido, de hasta 100 caracteres.")
    return v


def validar_clave(v: str) -> str:
    if len(v) < 8:
        raise ValueError("La contraseña necesita 8 caracteres o más.")
    if len(v.encode()) > MAX_BYTES or "\0" in v:
        raise ValueError("La contraseña es demasiado larga.")
    return v


class ClaveNueva(BaseModel):
    clave: str
    clave_repetida: str

    _clave = field_validator("clave")(validar_clave)

    @field_validator("clave_repetida")
    @classmethod
    def iguales(cls, v: str, info: ValidationInfo) -> str:
        if "clave" in info.data and v != info.data["clave"]:  # si la clave ya falló, se avisa solo de eso
            raise ValueError("Las dos contraseñas no coinciden.")
        return v


class RegistroEntrada(ClaveNueva):
    """Sin rol: el que mande el cliente se ignora."""

    nombre_usuario: str
    correo: str

    _correo = field_validator("correo")(validar_correo)

    @field_validator("nombre_usuario")
    @classmethod
    def nombre(cls, v: str) -> str:
        if not NOMBRE.fullmatch(v):
            raise ValueError("Usa de 3 a 30 letras sin tilde, números, puntos o guiones.")
        return v


class LoginEntrada(BaseModel):
    nombre_usuario: str
    clave: str


# --------------------------------------------------------------------------- registro y login


def duplicado(campo: str) -> ErrorApi:
    que = "Ese nombre de usuario" if campo == "nombre_usuario" else "Ese correo"
    return ErrorApi(409, "USUARIO_DUPLICADO", f"{que} ya está en uso.", campo)


def guardar(s: Session) -> None:
    """Confirma los cambios. Si otro se quedó antes con el nombre o el correo, lo dice la base de datos."""
    try:
        s.commit()
    except IntegrityError as e:
        s.rollback()
        raise duplicado("correo" if "uq_usuario_correo" in str(e.orig) else "nombre_usuario") from e


def registrar(s: Session, datos: RegistroEntrada) -> Usuario:
    if datos.nombre_usuario.lower() == NOMBRE_ADMIN:
        raise duplicado("nombre_usuario")
    u = Usuario(nombre_usuario=datos.nombre_usuario, correo=datos.correo, clave_hash=hash_clave(datos.clave))
    s.add(u)
    guardar(s)
    return u


def entrar(s: Session, nombre: str, clave: str) -> Usuario:
    u = None
    if NOMBRE.fullmatch(nombre):
        # Con la fila bloqueada, varios intentos a la vez no se saltan la cuenta de fallos
        u = s.scalar(select(Usuario).where(func.lower(Usuario.nombre_usuario) == nombre.lower()).with_for_update())
    if u and u.bloqueado_hasta and u.bloqueado_hasta > ahora():
        raise ErrorApi(429, "DEMASIADOS_INTENTOS", "Demasiados intentos. Espera unos minutos y vuelve a probar.")
    if not clave_correcta(clave, u.clave_hash if u else HASH_FALSO) or u is None:
        if u:
            u.intentos_fallidos += 1
            if u.intentos_fallidos >= MAX_FALLOS:
                u.intentos_fallidos, u.bloqueado_hasta = 0, ahora() + ESPERA
            s.commit()
        raise ErrorApi(401, "CREDENCIALES_INVALIDAS", "Usuario o contraseña incorrectos.")
    if not u.activo:
        raise ErrorApi(403, "CUENTA_DESACTIVADA", "Esta cuenta está desactivada. Habla con el administrador.")
    u.intentos_fallidos, u.bloqueado_hasta, u.ultimo_acceso = 0, None, ahora()
    s.commit()
    return u
