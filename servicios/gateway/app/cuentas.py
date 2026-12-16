"""Cómo está la cuenta ahora mismo. El token dura 8 horas; sin esto, una cuenta desactivada seguiría entrando hasta que venza."""

import time
from collections.abc import Awaitable, Callable

from app.autorizador import Sesion, no_autorizado
from app.errores import ErrorGateway

RECUERDO_S = 30
NO_EXISTE: dict = {}
reloj = time.monotonic
_vistas: dict[int, tuple[float, dict]] = {}  # usuario_id -> (hasta cuándo vale, cuenta)


def olvidar() -> None:
    _vistas.clear()


async def vigente(sesion: Sesion, pedir: Callable[[int], Awaitable[dict | None]]) -> Sesion:
    """La sesión con el rol actual de la cuenta. `pedir` pregunta a ms-usuarios y devuelve None si no responde: entonces
    vale lo último que se supo y, si no se sabía nada, el token."""
    vence, cuenta = _vistas.get(sesion.usuario_id, (0.0, None))
    if reloj() >= vence:
        nueva = await pedir(sesion.usuario_id)
        if nueva is not None:
            cuenta = nueva
            _vistas[sesion.usuario_id] = (reloj() + RECUERDO_S, cuenta)
    if cuenta is None:
        return sesion
    if not cuenta:
        raise no_autorizado("Esa cuenta ya no existe.")
    if not cuenta["activo"]:
        raise ErrorGateway(403, "CUENTA_DESACTIVADA", "Esta cuenta está desactivada. Habla con el administrador.")
    return Sesion(sesion.usuario_id, cuenta["nombre_usuario"], cuenta["rol"])
