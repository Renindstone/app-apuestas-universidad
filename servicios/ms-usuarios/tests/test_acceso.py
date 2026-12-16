from concurrent.futures import ThreadPoolExecutor

import jwt
import pytest
from app import main, modelos
from app.config import ajustes
from conftest import ANA, SECRETO, entrar, registrar
from sqlalchemy import select, update


def test_registro_crea_un_apostador_aunque_pida_otro_rol(api):
    r = api.post("/auth/registro", json=ANA | {"rol": "ADMIN"})
    assert (r.status_code, r.json()["rol"], set(r.json())) == (201, "APOSTADOR", {"id", "nombre_usuario", "rol"})


@pytest.mark.parametrize("cambio, campo", [
    ({"nombre_usuario": "ab"}, "nombre_usuario"), ({"nombre_usuario": "ana maria"}, "nombre_usuario"),
    ({"nombre_usuario": "a" * 31}, "nombre_usuario"), ({"nombre_usuario": "ana\n"}, "nombre_usuario"),
    ({"correo": "ana@"}, "correo"), ({"correo": "a\x00na@correo.pe"}, "correo"), ({"correo": "a" * 95 + "@correo.pe"}, "correo"),
    ({"clave": "1234567", "clave_repetida": "1234567"}, "clave"),
    ({"clave": "ñ" * 40, "clave_repetida": "ñ" * 40}, "clave"),  # 80 bytes
    ({"clave_repetida": "otra-clave"}, "clave_repetida"), ({"clave": None}, "clave")])
def test_registro_dice_que_campo_esta_mal(api, cambio, campo):
    r = api.post("/auth/registro", json=ANA | cambio)
    assert (r.status_code, r.json()["error"], r.json()["campo"]) == (400, "DATO_INVALIDO", campo)
    assert r.json()["detalle"].endswith(".") and "error" not in r.json()["detalle"].lower()


@pytest.mark.parametrize("otra, campo", [({"nombre_usuario": "ANA", "correo": "b@correo.pe"}, "nombre_usuario"),
                                         ({"nombre_usuario": "bea", "correo": "ANA@Correo.pe"}, "correo"),
                                         ({"nombre_usuario": "Admin", "correo": "b@correo.pe"}, "nombre_usuario")])
def test_usuario_y_correo_unicos_sin_mirar_mayusculas(api, otra, campo):
    registrar(api)
    r = api.post("/auth/registro", json=ANA | otra)
    assert (r.status_code, r.json()["error"], r.json()["campo"]) == (409, "USUARIO_DUPLICADO", campo)


def test_dos_registros_a_la_vez_dan_un_201_y_un_409(api):
    with ThreadPoolExecutor(2) as hilos:
        codigos = sorted(hilos.map(lambda _: api.post("/auth/registro", json=ANA).status_code, range(2)))
    assert codigos == [201, 409]


def test_login_da_un_token_de_8_horas(api):
    cuenta = registrar(api)
    r = entrar(api, "ANA")
    datos = jwt.decode(r.json()["token"], SECRETO, algorithms=["HS256"])
    assert datos["exp"] - datos["iat"] == r.json()["expira_en"] == 28800
    assert (datos["sub"], datos["usuario"], datos["rol"]) == (str(cuenta["id"]), "ana", "APOSTADOR")
    assert r.json()["usuario"] == cuenta


def test_mismo_mensaje_si_falla_el_usuario_o_la_clave(api):
    registrar(api)
    malas = [entrar(api, clave="otra-clave"), entrar(api, "nadie"), entrar(api, "a\x00"), entrar(api, clave="x" * 200)]
    assert {(r.status_code, r.text) for r in malas} == {(401, malas[0].text)}
    assert malas[0].json()["error"] == "CREDENCIALES_INVALIDAS"


def test_cinco_fallos_bloquean_15_minutos_y_entrar_bien_borra_la_cuenta(api, reloj):
    registrar(api)
    assert [entrar(api, clave="mala-clave").status_code for _ in range(4)] == [401] * 4
    assert entrar(api).status_code == 200
    assert [entrar(api, clave="mala-clave").status_code for _ in range(5)] == [401] * 5
    r = entrar(api)
    assert (r.status_code, r.json()["error"]) == (429, "DEMASIADOS_INTENTOS")
    reloj.avanza(minutes=14)
    assert entrar(api).status_code == 429
    reloj.avanza(minutes=2)
    assert entrar(api).status_code == 200


def test_cuenta_desactivada_no_entra(api):
    registrar(api)
    with modelos.Sesion.begin() as s:
        s.execute(update(modelos.Usuario).values(activo=False))
    assert entrar(api, clave="mala-clave").status_code == 401  # no revela que existe
    assert (entrar(api).status_code, entrar(api).json()["error"]) == (403, "CUENTA_DESACTIVADA")


def test_sin_clave_interna_responde_403(api_sin_clave):
    assert api_sin_clave.get("/health").status_code == 200
    r = entrar(api_sin_clave)
    assert (r.status_code, r.json()["error"]) == (403, "NO_INTERNO")


def test_la_clave_no_se_guarda(api):
    registrar(api)
    with modelos.Sesion() as s:
        u = s.scalar(select(modelos.Usuario))
        assert u.clave_hash.startswith("$2") and "clave-de-ana" not in u.clave_hash


def test_el_admin_se_crea_una_sola_vez_con_ADMIN_CLAVE(api, monkeypatch):
    monkeypatch.setattr(ajustes, "admin_clave", "corta")
    main.crear_admin()
    assert entrar(api, "admin", "corta").status_code == 401
    monkeypatch.setattr(ajustes, "admin_clave", "clave-del-admin")
    main.crear_admin()
    monkeypatch.setattr(ajustes, "admin_clave", "otra-distinta")
    main.crear_admin()
    r = entrar(api, "admin", "clave-del-admin")
    assert (r.status_code, r.json()["usuario"]["rol"]) == (200, "ADMIN")
