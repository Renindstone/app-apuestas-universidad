import pytest
from conftest import ANA, como, entrar, registrar


@pytest.fixture
def ana(api):
    return como(registrar(api)["id"])


def test_perfil_sin_usuario_o_con_uno_que_no_existe(api):
    assert api.get("/me").status_code == 401
    assert (api.get("/me", headers=como(99)).status_code, api.get("/interno/usuarios/99").status_code) == (404, 404)


def test_ninguna_respuesta_trae_el_hash(api, ana):
    textos = [api.get("/me", headers=ana).text, api.get("/", headers=como(1, "ADMIN")).text, api.get("/interno/usuarios/1").text,
              entrar(api).text]
    assert not [t for t in textos if "hash" in t or "$2" in t]


def test_cambiar_el_correo(api, ana):
    r = api.put("/me", json={"correo": "Nueva@Correo.pe"}, headers=ana)
    assert (r.status_code, r.json()["correo"], api.get("/me", headers=ana).json()["correo"]) == (200, "nueva@correo.pe", "nueva@correo.pe")
    registrar(api, nombre_usuario="bea", correo="bea@correo.pe")
    r = api.put("/me", json={"correo": "BEA@correo.pe"}, headers=ana)
    assert (r.status_code, r.json()["campo"]) == (409, "correo")


def test_cambiar_la_clave_pide_la_actual(api, ana):
    nueva = {"clave": "clave-nueva", "clave_repetida": "clave-nueva"}
    r = api.put("/me/clave", json=nueva | {"clave_actual": "no-es-esta"}, headers=ana)
    assert (r.status_code, r.json()["campo"]) == (400, "clave_actual")
    assert api.put("/me/clave", json=nueva | {"clave_actual": ANA["clave"]}, headers=ana).status_code == 200
    assert (entrar(api).status_code, entrar(api, clave="clave-nueva").status_code) == (401, 200)


@pytest.mark.parametrize("banca", [-1, 10.555, "mucho", 99999999999, None])
def test_banca_negativa_o_con_tres_decimales_responde_400(api, ana, banca):
    r = api.put("/me/banca", json={"banca": banca, "moneda": "PEN"}, headers=ana)
    assert (r.status_code, r.json()["campo"]) == (400, "banca")


def test_cambiar_la_banca(api, ana):
    r = api.put("/me/banca", json={"banca": 500.5, "moneda": "USD"}, headers=ana)
    assert (r.json()["banca"], r.json()["moneda"]) == (500.5, "USD")
    assert api.get("/interno/usuarios/1").json() == {
        "id": 1, "nombre_usuario": "ana", "rol": "APOSTADOR", "activo": True, "banca": 500.5, "moneda": "USD"}
    assert api.put("/me/banca", json={"banca": 1, "moneda": "XXX"}, headers=ana).json()["campo"] == "moneda"
