import pytest
from app.errores import ErrorGateway
from app.rutas import resolver


@pytest.mark.parametrize("metodo, ruta, servicio, destino, acceso", [
    ("POST", "/api/usuarios/auth/login", "MS-USUARIOS", "/auth/login", "publico"),
    ("POST", "/api/usuarios/auth/registro", "MS-USUARIOS", "/auth/registro", "publico"),
    ("GET", "/api/usuarios/me", "MS-USUARIOS", "/me", "sesion"),
    ("PUT", "/api/usuarios/me/clave", "MS-USUARIOS", "/me/clave", "sesion"),
    ("GET", "/api/usuarios", "MS-USUARIOS", "/", "admin"),
    ("GET", "/api/usuarios/", "MS-USUARIOS", "/", "admin"),
    ("PATCH", "/api/usuarios/7", "MS-USUARIOS", "/7", "admin"),
    ("GET", "/api/futbol/matches", "NUCLEO", "/matches", "sesion"),
    ("GET", "/api/futbol/matches/Espa%C3%B1a%20vs%20Italia/analysis", "NUCLEO", "/matches/España vs Italia/analysis", "sesion"),
    ("GET", "/api/futbol/radar", "NUCLEO", "/radar", "sesion"),
    ("POST", "/api/futbol/odds/evaluate", "NUCLEO", "/odds/evaluate", "sesion"),
    ("POST", "/api/futbol/combos/evaluate", "NUCLEO", "/combos/evaluate", "sesion"),
    ("GET", "/api/apuestas/del-dia", "MS-APUESTAS", "/del-dia", "sesion"),
    ("GET", "/api/apuestas/historial", "MS-APUESTAS", "/historial", "sesion"),
    ("GET", "/api/apuestas/contador", "MS-APUESTAS", "/contador", "sesion"),
    ("GET", "/api/apuestas/corte", "MS-APUESTAS", "/corte", "sesion"),
    ("GET", "/api/apuestas/recomendaciones/7/fallo", "MS-APUESTAS", "/recomendaciones/7/fallo", "sesion"),
    ("GET", "/api/apuestas/mias", "MS-APUESTAS", "/mias", "sesion"),
    ("POST", "/api/apuestas/mias", "MS-APUESTAS", "/mias", "sesion"),
    ("POST", "/api/apuestas/mias/combinadas", "MS-APUESTAS", "/mias/combinadas", "sesion"),
    ("GET", "/api/apuestas/rendimiento", "MS-APUESTAS", "/rendimiento", "sesion"),
    ("GET", "/api/futbol/teams/5/logo", "NUCLEO", "/teams/5/logo", "publico"),
    ("GET", "/api/futbol/teams/Arsenal/absences", "NUCLEO", "/teams/Arsenal/absences", "sesion"),
    ("POST", "/api/futbol/absences", "NUCLEO", "/absences", "admin"),
    ("GET", "/api/carga/estado", "MS-CARGA-DATOS", "/estado", "admin"),
    ("GET", "/api/carga/ejecuciones", "MS-CARGA-DATOS", "/ejecuciones", "admin"),
    ("POST", "/api/carga/sincronizaciones", "MS-CARGA-DATOS", "/sincronizaciones", "admin"),
    ("GET", "/api/carga/sincronizaciones/actual", "MS-CARGA-DATOS", "/sincronizaciones/actual", "admin"),
    ("GET", "/api/futbol/status", "NUCLEO", "/status", "admin")])
def test_tabla_de_rutas(metodo, ruta, servicio, destino, acceso):
    d = resolver(metodo, ruta)
    assert (d.servicio, d.ruta, d.acceso) == (servicio, destino, acceso)


@pytest.mark.parametrize("ruta", [
    "/api/apuestas/interno/x", "/api/futbol/interno/carga/lotes", "/api/futbol/interno/candidatas", "/api/usuarios/interno/usuarios/1", "/api/usuarios/%69nterno/usuarios/1", "/api/usuarios/Interno/usuarios/1",
    "/api/usuarios/%2569nterno/usuarios/1", "/api/futbol/x/../interno/a", "/api/futbol/%2e%2e/interno/a",
    "/api/usuarios//interno/usuarios/1", "/api/futbol/matches/interno", "/api/futbol/matches/..%5cinterno",
    "/api/futbol/matches/%25252569nterno"])
def test_las_rutas_internas_no_salen(ruta):
    with pytest.raises(ErrorGateway) as e:
        resolver("GET", ruta)
    assert e.value.estado in (403, 404)


@pytest.mark.parametrize("metodo, ruta", [
    # Las apuestas ya no son del núcleo
    ("GET", "/api/futbol/sync"), ("POST", "/api/futbol/sync"), ("GET", "/api/carga/docs"), ("DELETE", "/api/carga/ejecuciones"),
    ("GET", "/api/futbol/picks"), ("GET", "/api/futbol/picks/record"), ("GET", "/api/futbol/picks/7/failure"), ("GET", "/api/futbol/bets"),
    ("POST", "/api/futbol/bets"), ("POST", "/api/futbol/combos"), ("GET", "/api/futbol/performance"), ("PUT", "/api/futbol/bankroll"),
    ("DELETE", "/api/apuestas/mias"), ("GET", "/api/apuestas/recomendaciones/x/fallo"), ("GET", "/api/apuestas/docs"),
    ("GET", "/api/futbol/captures"), ("GET", "/api/futbol/me"), ("POST", "/api/futbol/radar/investigate"),
    ("GET", "/api/futbol/docs"), ("GET", "/api/futbol/openapi.json"), ("GET", "/api/otra"), ("GET", "/"), ("GET", "/api/futbol"),
    ("DELETE", "/api/usuarios/7"), ("GET", "/api/usuarios/auth/login"), ("GET", "/api/futbolito/matches"),
    ("GET", "/api/futbol/matchesx"), ("GET", "/api/futbol/matches\n")])
def test_lo_que_no_esta_en_la_tabla_responde_404(metodo, ruta):
    with pytest.raises(ErrorGateway) as e:
        resolver(metodo, ruta)
    assert (e.value.estado, e.value.codigo) == (404, "RUTA_NO_ENCONTRADA")
