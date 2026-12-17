"""El gateway entero, con servicios de mentira detrás."""

import httpx
import pytest
from app import main
from app.registro import Registro
from fastapi.testclient import TestClient
from test_autorizador import token


class Servicios:
    """Contesta por todos los servicios y apunta lo que recibe."""

    def __init__(self):
        self.pedidas: list[httpx.Request] = []
        self.cuenta = {"id": 7, "nombre_usuario": "ana", "rol": "APOSTADOR", "activo": True, "banca": 0, "moneda": "PEN"}
        self.caidos: set[str] = set()

    def __call__(self, r: httpx.Request) -> httpx.Response:
        if r.url.host in self.caidos:
            raise httpx.ConnectError("caído", request=r)
        if r.url.path.startswith("/interno/usuarios/"):
            return httpx.Response(200, json=self.cuenta) if self.cuenta else httpx.Response(404, json={})
        self.pedidas.append(r)
        return httpx.Response(418, json={"eco": r.url.path}, headers={"x-propia": "si", "connection": "close"})

    @property
    def ultima(self) -> httpx.Request:
        return self.pedidas[-1]


@pytest.fixture
def servicios():
    return Servicios()


@pytest.fixture
def reloj(monkeypatch):
    hora = [1000.0]
    monkeypatch.setattr(main.cuentas, "reloj", lambda: hora[0])
    return hora


@pytest.fixture
def api(servicios, monkeypatch, reloj):
    registro = Registro()
    registro.guardar({"MS-USUARIOS": ["http://usuarios:8081"], "NUCLEO": ["http://n1:8084", "http://n2:8084"]})
    monkeypatch.setattr(main, "registro", registro)
    monkeypatch.setattr(main, "cliente", httpx.AsyncClient(transport=httpx.MockTransport(servicios)))
    main.cuentas.olvidar()
    return TestClient(main.app)


ANA = {"Authorization": f"Bearer {token()}"}


def error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]


def test_borra_las_cabeceras_falsas_y_pone_las_del_token(api, servicios):
    api.get("/api/futbol/matches", headers=ANA | {"X-Usuario-Id": "1", "X-Usuario-Rol": "ADMIN", "X-Clave-Interna": "x", "Cookie": "a=b"})
    h = servicios.ultima.headers
    assert (h["x-usuario-id"], h["x-usuario-rol"], h["x-clave-interna"]) == ("7", "APOSTADOR", "interna")
    assert "authorization" not in h and "cookie" not in h
    api.post("/api/usuarios/auth/login", json={}, headers={"X-Usuario-Id": "1"})
    assert "x-usuario-id" not in servicios.ultima.headers and servicios.ultima.headers["x-clave-interna"] == "interna"


def test_sin_token_no_llega_nada_al_servicio(api, servicios):
    assert error(api.get("/api/futbol/matches")) == (401, "NO_AUTORIZADO")
    assert servicios.pedidas == []


def test_un_apostador_no_entra_en_rutas_de_admin(api, servicios):
    for r in (api.get("/api/usuarios", headers=ANA), api.post("/api/carga/sincronizaciones", headers=ANA), api.get("/api/carga/estado", headers=ANA)):
        assert error(r) == (403, "SIN_PERMISO")
    assert servicios.pedidas == []


def test_cuenta_desactivada_pierde_el_acceso_al_pasar_30_segundos(api, servicios, reloj):
    assert api.get("/api/futbol/matches", headers=ANA).status_code == 418
    servicios.cuenta["activo"] = False
    reloj[0] += 31
    assert error(api.get("/api/futbol/matches", headers=ANA)) == (403, "CUENTA_DESACTIVADA")


def test_cuenta_borrada_no_entra(api, servicios):
    servicios.cuenta = None
    assert error(api.get("/api/futbol/matches", headers=ANA)) == (401, "NO_AUTORIZADO")


def test_el_rol_que_vale_es_el_de_la_cuenta_no_el_del_token(api, servicios):
    antiguo = {"Authorization": f"Bearer {token(rol='ADMIN')}"}
    assert error(api.get("/api/usuarios", headers=antiguo)) == (403, "SIN_PERMISO")


def test_si_usuarios_no_responde_se_fia_del_token(api, servicios):
    servicios.caidos = {"usuarios"}
    assert api.get("/api/futbol/matches", headers=ANA).status_code == 418
    assert error(api.post("/api/usuarios/auth/login", json={})) == (503, "SERVICIO_NO_DISPONIBLE")


def test_si_usuarios_se_cae_recuerda_que_la_cuenta_estaba_desactivada(api, servicios, reloj):
    servicios.cuenta["activo"] = False
    assert api.get("/api/futbol/matches", headers=ANA).status_code == 403
    servicios.caidos = {"usuarios"}
    reloj[0] += 3600
    assert api.get("/api/futbol/matches", headers=ANA).status_code == 403


def test_si_usuarios_se_cae_no_le_pregunta_en_cada_peticion(api, servicios, reloj, monkeypatch):
    """Cada pregunta a un servicio apagado son unos segundos de espera: sin esto, todas las pantallas irían lentas."""
    preguntas = []

    async def sin_respuesta(usuario_id):
        preguntas.append(usuario_id)

    monkeypatch.setattr(main, "pedir_cuenta", sin_respuesta)
    for _ in range(3):
        assert api.get("/api/futbol/matches", headers=ANA).status_code == 418
    assert len(preguntas) == 1
    reloj[0] += 11  # pero vuelve a probar pronto, por si ya se encendió
    api.get("/api/futbol/matches", headers=ANA)
    assert len(preguntas) == 2


def test_servicio_sin_copias_responde_503_con_su_nombre(api):
    main.registro = Registro()
    r = api.post("/api/usuarios/auth/login", json={})
    assert error(r) == (503, "SERVICIO_NO_DISPONIBLE") and "MS-USUARIOS" in r.json()["detalle"]


def test_reparte_entre_dos_copias(api, servicios):
    for _ in range(4):
        api.get("/api/futbol/matches", headers=ANA)
    assert sorted(r.url.host for r in servicios.pedidas) == ["n1", "n1", "n2", "n2"]


def test_un_get_prueba_con_otra_copia_y_un_post_no(api, servicios):
    servicios.caidos = {"n1"}
    assert [api.get("/api/futbol/matches", headers=ANA).status_code for _ in range(2)] == [418, 418]
    assert sorted(api.post("/api/futbol/odds/evaluate", json={}, headers=ANA).status_code for _ in range(2)) == [418, 503]


def test_si_solo_hay_una_copia_no_se_prueba_dos_veces(api, servicios):
    """Son 2 segundos de espera por intento, y el segundo iría al mismo sitio."""
    main.registro.guardar({"NUCLEO": ["http://n1:8084"]})
    servicios.caidos = {"n1"}
    intentos = []
    direccion = main.registro.direccion
    main.registro.direccion = lambda s: intentos.append(s) or direccion(s)
    assert error(api.get("/api/futbol/matches", headers=ANA)) == (503, "SERVICIO_NO_DISPONIBLE")
    assert intentos.count("NUCLEO") == 1


def test_si_eureka_se_cae_usa_la_ultima_direccion():
    r = Registro()
    r.guardar({"NUCLEO": ["http://n1:8084"]})
    r.guardar({})  # Eureka recién reiniciado: todavía no conoce a nadie
    assert (r.direccion("NUCLEO"), r.copias()["NUCLEO"]) == ("http://n1:8084", 0)


def test_lee_las_direcciones_de_eureka():
    datos = {"applications": {"application": [{"name": "NUCLEO", "instance": [
        {"hostName": "172.18.0.5", "port": {"$": 8084}, "status": "UP"}, {"hostName": "172.18.0.6", "port": {"$": 8084}, "status": "DOWN"}]}]}}
    assert Registro.leer(datos) == {"NUCLEO": ["http://172.18.0.5:8084"]}


def test_conserva_codigo_cuerpo_consulta_e_idioma(api, servicios):
    r = api.post("/api/futbol/odds/evaluate?dia=2026-12-16&x=a%20b", json={"a": 1}, headers=ANA | {"Accept-Language": "en"})
    u = servicios.ultima
    assert (r.status_code, r.json(), r.headers["x-propia"]) == (418, {"eco": "/odds/evaluate"}, "si")
    assert (dict(u.url.params), u.read(), u.headers["accept-language"]) == ({"dia": "2026-12-16", "x": "a b"}, b'{"a":1}', "en")


def test_una_ruta_con_espacios_llega_entera(api, servicios):
    api.get("/api/futbol/matches/Espa%C3%B1a%20vs%20Italia/analysis", headers=ANA)
    assert servicios.ultima.url.path == "/matches/España vs Italia/analysis"


def test_estado_no_pide_token(api):
    assert api.get("/api/estado").json() == [{"servicio": "MS-APUESTAS", "copias": 0}, {"servicio": "MS-CARGA-DATOS", "copias": 0}, {"servicio": "MS-USUARIOS", "copias": 1}, {"servicio": "NUCLEO", "copias": 2}]


def test_cors_solo_acepta_el_panel(api):
    pedir = lambda origen: api.options("/api/futbol/matches", headers={  # noqa: E731
        "Origin": origen, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
    assert pedir("http://localhost:8090").headers["access-control-allow-origin"] == "http://localhost:8090"
    assert "access-control-allow-origin" not in pedir("http://malo.pe").headers
    # También los errores: sin esto el navegador no deja leer el 401
    assert "access-control-allow-origin" in api.get("/api/futbol/matches", headers={"Origin": "http://localhost:8090"}).headers
