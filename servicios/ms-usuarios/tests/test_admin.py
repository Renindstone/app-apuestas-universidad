import pytest
from app import main, modelos
from conftest import como, entrar, registrar
from sqlalchemy import update


@pytest.fixture
def admin(api):
    main.crear_admin()
    return como(entrar(api, "admin", "clave-del-admin").json()["usuario"]["id"], "ADMIN")


def test_un_apostador_no_ve_la_lista(api, admin):
    ana = como(registrar(api)["id"])
    for r in (api.get("/", headers=ana), api.patch("/1", json={"activo": False}, headers=ana)):
        assert (r.status_code, r.json()["error"]) == (403, "SIN_PERMISO")


def test_buscar_por_nombre_o_correo(api, admin):
    registrar(api)
    registrar(api, nombre_usuario="bea", correo="bea@otro.pe")
    nombres = lambda **q: [u["nombre_usuario"] for u in api.get("/", params=q, headers=admin).json()["usuarios"]]  # noqa: E731
    assert (nombres(), nombres(buscar="AN"), nombres(buscar="otro.pe"), nombres(buscar="%"), nombres(buscar="\x00")) == (
        ["admin", "ana", "bea"], ["ana"], ["bea"], [], [])


def test_la_lista_va_de_20_en_20(api, admin):
    with modelos.Sesion.begin() as s:
        s.add_all(modelos.Usuario(nombre_usuario=f"u{i:02}", correo=f"u{i}@correo.pe", clave_hash="x") for i in range(25))
    una, dos = (api.get("/", params={"pagina": p}, headers=admin).json() for p in (1, 2))
    assert (una["total"], len(una["usuarios"]), len(dos["usuarios"]), dos["pagina"]) == (26, 20, 6, 2)
    assert api.get("/", params={"pagina": 0}, headers=admin).status_code == 400


def test_el_admin_desactiva_y_cambia_el_rol(api, admin):
    ana = registrar(api)["id"]
    assert api.patch(f"/{ana}", json={"activo": False}, headers=admin).json()["activo"] is False
    assert entrar(api).status_code == 403
    r = api.patch(f"/{ana}", json={"activo": True, "rol": "ADMIN"}, headers=admin).json()
    assert (r["activo"], r["rol"], entrar(api).json()["usuario"]["rol"]) == (True, "ADMIN", "ADMIN")
    assert api.patch(f"/{ana}", json={"rol": "JEFE"}, headers=admin).json()["campo"] == "rol"


@pytest.mark.parametrize("cambio", [{"activo": False}, {"rol": "APOSTADOR"}])
def test_el_admin_no_puede_desactivarse_ni_quitarse_el_rol(api, admin, cambio):
    r = api.patch(f"/{admin['X-Usuario-Id']}", json=cambio, headers=admin)
    assert (r.status_code, r.json()["error"]) == (409, "ADMIN_PROTEGIDO")


def test_siempre_queda_un_admin_activo(api, admin):
    """Dos administradores que se quitan el uno al otro con la pantalla sin recargar."""
    bea = registrar(api, nombre_usuario="bea", correo="bea@correo.pe")["id"]
    api.patch(f"/{bea}", json={"rol": "ADMIN"}, headers=admin)
    with modelos.Sesion.begin() as s:
        s.execute(update(modelos.Usuario).where(modelos.Usuario.id == bea).values(activo=False))
    assert api.patch(f"/{admin['X-Usuario-Id']}", json={"activo": False}, headers=como(bea, "ADMIN")).status_code == 409


def test_cuenta_que_no_existe_responde_404(api, admin):
    assert api.patch("/999", json={"activo": False}, headers=admin).status_code == 404


def test_un_fallo_inesperado_responde_500_con_el_formato_comun(api, monkeypatch):
    from app import usuarios

    monkeypatch.setattr(usuarios, "buscar_id", lambda *_: 1 / 0)
    r = api.get("/me", headers=como(1))
    assert (r.status_code, r.json()["error"]) == (500, "ERROR_INTERNO") and "division" not in r.text
