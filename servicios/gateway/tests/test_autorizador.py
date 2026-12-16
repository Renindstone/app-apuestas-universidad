import base64
import json
import time

import jwt
import pytest
from pydantic import ValidationError

from app.autorizador import Sesion, leer_token
from app.config import Ajustes, ajustes
from app.errores import ErrorGateway


def token(clave=None, algoritmo="HS256", quitar=(), **cambio) -> str:
    datos = {"sub": "7", "usuario": "ana", "rol": "APOSTADOR", "iat": int(time.time()), "exp": int(time.time()) + 60} | cambio
    return jwt.encode({k: v for k, v in datos.items() if k not in quitar}, clave or ajustes.jwt_secret, algorithm=algoritmo)


def sin_firma() -> str:
    parte = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{parte({'alg': 'none', 'typ': 'JWT'})}.{parte({'sub': '7', 'usuario': 'ana', 'rol': 'ADMIN', 'exp': 9999999999})}."


def test_token_bueno():
    assert leer_token(f"Bearer {token()}") == Sesion(7, "ana", "APOSTADOR")


@pytest.mark.parametrize("cabecera", [
    None, "", "Bearer ", "Bearer no-es-un-token", token(), f"Basic {token()}",
    f"Bearer {token(exp=int(time.time()) - 1)}", f"Bearer {token(clave='otra-clave-de-mas-de-32-caracteres-xx')}",
    f"Bearer {token(algoritmo='HS512')}", f"Bearer {sin_firma()}", f"Bearer {token(quitar=['rol'])}",
    f"Bearer {token(quitar=['exp'])}", f"Bearer {token(quitar=['sub'])}", f"Bearer {token(sub='ana')}"])
def test_token_vencido_mal_firmado_sin_rol_o_con_algoritmo_none_responde_401(cabecera):
    with pytest.raises(ErrorGateway) as e:
        leer_token(cabecera)
    assert (e.value.estado, e.value.codigo) == (401, "NO_AUTORIZADO")


def test_no_arranca_con_un_secreto_corto():
    with pytest.raises(ValidationError):
        Ajustes(jwt_secret="corto")
