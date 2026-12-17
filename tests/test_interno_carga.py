"""Lo que ms-carga-datos pregunta al núcleo: qué falta por bajar, y que entrene."""

import threading
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks
from sqlalchemy.exc import OperationalError
from test_lotes import AHORA, JUGADO, calendario, detalle, enviar, fila, interno, partido, resultados, s  # noqa: F401

from apuestas.api import interno_carga
from apuestas.core.competitions import COMPETITIONS, season_start_year
from apuestas.db import models as m
from apuestas.ingest import store
from apuestas.services import picks

ACTUAL = season_start_year(datetime.now(UTC).date())


def pendientes(interno, **p) -> dict:  # noqa: F811
    r = interno.get("/interno/carga/pendientes", params=p)
    assert r.status_code == 200, r.text
    return r.json()


def test_pendientes_separa_proximos_jugados_y_alineaciones(interno, s):  # noqa: F811
    horas = {1: -80, 2: -4, 3: -1, 4: 1, 5: 30, 6: 24 * 6}  # id de BSD -> horas desde ahora
    enviar(interno, calendario(*(partido(i, AHORA + timedelta(hours=h), "finished" if h < -3 else "scheduled", local=(i * 10, f"Local {i}"), visitante=(i * 10 + 1, f"Visita {i}"))
                                 for i, h in horas.items())))
    r = pendientes(interno)
    ids = lambda k: [x["bsd_id"] for x in r[k]]  # noqa: E731
    assert (ids("played"), ids("upcoming"), ids("lineups")) == ([2, 1], [3, 4, 5], [4])  # los jugados, del más nuevo al más viejo
    assert ids("played") == [2, 1] and [x["bsd_id"] for x in pendientes(interno, limite=1)["played"]] == [2]
    assert [x["bsd_id"] for x in pendientes(interno, dias=7)["upcoming"]] == [3, 4, 5, 6]
    assert datetime.fromisoformat(r["lineups"][0]["kickoff_utc"]) == AHORA + timedelta(hours=1)


def test_con_detalle_ya_no_esta_pendiente(interno, s):  # noqa: F811
    enviar(interno, calendario(partido()))
    (p,) = pendientes(interno)["played"]
    enviar(interno, detalle(p["match_id"]))
    assert pendientes(interno)["played"] == []


def test_un_detalle_de_antes_de_acabar_no_es_el_definitivo(interno, s):  # noqa: F811
    """La alineación probable se entregó al día siguiente, o BSD tardó en dar el partido por terminado."""
    enviar(interno, calendario(partido()))
    (p,) = pendientes(interno)["played"]
    previa = detalle(p["match_id"], jugado=False)
    previa["contenido"]["detail"]["kickoff_utc"] = partido()["kickoff_utc"]
    mt, definitivo = s.get(m.Match, p["match_id"]), JUGADO + m.DETALLE_DEFINITIVO  # la regla de `pendientes`; SQLite no suma horas a fechas
    for cuerpo, vale in ((previa, False), (detalle(p["match_id"]), True)):
        enviar(interno, cuerpo)
        s.expire_all()
        assert (mt.details_fetched_at.replace(tzinfo=UTC) >= definitivo) == vale


def test_con_la_alineacion_confirmada_no_se_vuelve_a_buscar(interno, s):  # noqa: F811
    enviar(interno, calendario(partido(1, AHORA + timedelta(minutes=50), "scheduled")))
    mt = s.query(m.Match).one()
    for estado, esperan in (("predicted", 1), ("confirmed", 0)):
        mt.lineup_status = estado
        s.commit()
        assert len(pendientes(interno)["lineups"]) == esperan


def test_las_copas_menores_van_solo_con_estadisticas(interno, s):  # noqa: F811
    for i, liga in enumerate(("EPL", "UEL", "WCQ"), 1):
        enviar(interno, calendario(partido(i, local=(i * 10, f"L{i}"), visitante=(i * 10 + 1, f"V{i}")), partido(i + 50, AHORA + timedelta(hours=1), "scheduled",
               local=(i * 10 + 5, f"LL{i}"), visitante=(i * 10 + 6, f"VV{i}")), liga=liga))
    r = pendientes(interno)
    assert {x["bsd_id"]: x["stats_only"] for x in r["played"]} == {1: False, 2: True, 3: False}  # de selecciones, también el once
    assert [x["bsd_id"] for x in r["upcoming"]] == [x["bsd_id"] for x in r["lineups"]] == [51]  # de las copas menores, solo lo jugado


def test_known_lleva_el_resultado_que_ya_se_sabe(interno, s):  # noqa: F811
    """Ahorra una petición por partido: el resultado ya vino en el calendario."""
    enviar(interno, calendario(partido(), partido(2, AHORA + timedelta(hours=20), "scheduled")))
    r = pendientes(interno)
    sabido = r["played"][0]["known"]
    assert (sabido["id"], sabido["home_id"], sabido["home_goals"], sabido["status"]) == (1, 10, 2, "finished")
    assert r["upcoming"][0]["known"] is None


def test_con_el_nucleo_vacio_pide_cuatro_temporadas(interno, s):  # noqa: F811
    todas = list(range(ACTUAL - 3, ACTUAL + 1))
    assert pendientes(interno)["seasons"] == {"fdco": todas, "bsd": todas}
    ligas = [c.code for c in COMPETITIONS.values() if c.fd_code or c.fd_extra]
    for liga in ligas:
        # Si la primera carga se corta a la mitad, las ligas que faltan no pueden quedarse sin historial
        assert pendientes(interno)["seasons"]["fdco"] == todas, liga
        cuerpo = resultados(fila(f"Local {liga}", f"Visita {liga}"), liga=liga)
        cuerpo["contenido"]["seasons"] = {str(ACTUAL - 1): cuerpo["contenido"]["seasons"]["2026"]}
        enviar(interno, cuerpo)
    # Las copas y las selecciones solo están en BSD: si falló, o la clave se puso después, aún faltan
    copas = [c.code for c in COMPETITIONS.values() if not (c.fd_code or c.fd_extra)]
    for i, copa in enumerate(copas, 1):
        assert pendientes(interno)["seasons"] == {"fdco": [ACTUAL], "bsd": todas}, copa
        cuerpo = calendario(partido(i, local=(i * 10, f"Local {copa}"), visitante=(i * 10 + 1, f"Visita {copa}")), liga=copa)
        cuerpo["contenido"]["seasons"] = {str(ACTUAL - 1): cuerpo["contenido"]["seasons"]["2026"]}
        enviar(interno, cuerpo)
    assert pendientes(interno)["seasons"] == {"fdco": [ACTUAL], "bsd": [ACTUAL]}


@pytest.mark.parametrize("p", [{"dias": 0}, {"dias": 15}, {"limite": -1}, {"limite": 201}])
def test_limites(interno, p):  # noqa: F811
    assert interno.get("/interno/carga/pendientes", params=p).status_code == 400


# --------------------------------------------------------------------------- entrenar


@pytest.fixture
def pasos(monkeypatch):
    hechos = []
    paquete = SimpleNamespace(as_of=date(2026, 12, 16))
    monkeypatch.setattr(interno_carga.dedupe, "merge_safe", lambda _s: hechos.append("unir") or [{}, {}])
    monkeypatch.setattr(interno_carga.fitting, "fit_all", lambda: hechos.append("entrenar") or paquete)
    monkeypatch.setattr(interno_carga.fitting, "save_bundle", lambda _b: hechos.append("guardar"))
    monkeypatch.setattr(interno_carga.fitting, "store_team_ratings", lambda _b: hechos.append("ratings"))
    monkeypatch.setattr(interno_carga.queries, "warm_team_logos", lambda: hechos.append("escudos"))
    monkeypatch.setattr(interno_carga.seasons, "apply_tiers", lambda: hechos.append("temporadas") or {"EPL 2025-26": {}})
    monkeypatch.setattr(interno_carga, "hoy", lambda: date(2026, 12, 16))  # miércoles
    monkeypatch.setattr(interno_carga, "hay_partidos", lambda _s: True)
    return hechos


def test_entrenar_une_equipos_y_actualiza_el_modelo(interno, s, pasos):  # noqa: F811
    r = interno.post("/interno/carga/entrenamiento")
    assert (r.status_code, r.json()) == (200, {"model_as_of": "2026-12-16", "merged_teams": 2, "archived": 0})
    assert pasos == ["unir", "entrenar", "guardar", "ratings", "escudos"]


def test_contesta_sin_esperar_a_los_escudos(pasos, s):  # noqa: F811
    """La primera vez son casi 200, a 1,5 segundos cada uno: quien espera lo tomaría por un núcleo apagado."""
    despues = BackgroundTasks()
    assert interno_carga.entrenar(despues)["merged_teams"] == 2
    assert "escudos" not in pasos and len(despues.tasks) == 1


def test_el_mantenimiento_solo_los_lunes(interno, s, pasos, monkeypatch):  # noqa: F811
    monkeypatch.setattr(interno_carga, "hoy", lambda: date(2026, 12, 14))
    assert interno.post("/interno/carga/entrenamiento").json()["archived"] == 1 and "temporadas" in pasos


def test_entrenar_dos_veces_a_la_vez_responde_409(interno, s, pasos, monkeypatch):  # noqa: F811
    dentro, seguir, estados = threading.Event(), threading.Event(), []

    def lento():
        dentro.set()
        seguir.wait(5)
        return SimpleNamespace(as_of=date(2026, 12, 16))

    monkeypatch.setattr(interno_carga.fitting, "fit_all", lento)
    hilo = threading.Thread(target=lambda: estados.append(interno.post("/interno/carga/entrenamiento").status_code))
    hilo.start()
    assert dentro.wait(5)
    segunda = interno.post("/interno/carga/entrenamiento")
    seguir.set()
    hilo.join(10)
    assert (segunda.status_code, segunda.json()["error"], estados) == (409, "CONFLICTO", [200])
    assert interno.post("/interno/carga/entrenamiento").status_code == 200  # al acabar se puede repetir


def test_un_fallo_en_escudos_o_mantenimiento_no_estropea_el_entrenamiento(interno, s, pasos, monkeypatch):  # noqa: F811
    monkeypatch.setattr(interno_carga, "hoy", lambda: date(2026, 12, 14))
    for modulo, nombre in ((interno_carga.queries, "warm_team_logos"), (interno_carga.seasons, "apply_tiers")):
        monkeypatch.setattr(modulo, nombre, lambda: 1 / 0)
    assert interno.post("/interno/carga/entrenamiento").json() == {"model_as_of": "2026-12-16", "merged_teams": 2, "archived": 0}


def test_sin_partidos_para_entrenar_responde_400(interno, s, pasos, monkeypatch):  # noqa: F811
    monkeypatch.setattr(interno_carga.fitting, "fit_all", lambda: (_ for _ in ()).throw(AssertionError("no debe entrenar")))
    monkeypatch.setattr(interno_carga, "hay_partidos", lambda _s: False)
    r = interno.post("/interno/carga/entrenamiento")
    assert r.status_code == 400 and "partidos" in r.json()["detalle"]


# --------------------------------------------------------------------------- lo viejo caduca solo


def test_las_alineaciones_viejas_caducan_aunque_nadie_descargue(interno, s, monkeypatch):  # noqa: F811
    """Con ms-carga-datos apagado dos días, la alineación probable de hace dos días no puede pasar por la de hoy."""
    enviar(interno, calendario(partido(1, AHORA + timedelta(hours=20), "scheduled")))
    mt = s.query(m.Match).one()
    enviar(interno, detalle(mt.id, jugado=False))
    s.expire_all()
    mt.details_fetched_at = AHORA - timedelta(hours=49)
    s.query(m.Availability).update({"last_seen_at": AHORA - timedelta(days=8)})
    s.commit()
    monkeypatch.setattr(picks, "session_scope", interno_carga.session_scope)
    monkeypatch.setattr(picks, "load_bundle", lambda: "modelo")
    monkeypatch.setattr(picks, "_analyses", lambda *_: [])
    picks.candidates(store.datetime.now(UTC).date())
    s.expire_all()
    assert mt.lineup_status is None and s.query(m.Lineup).count() == 0 and s.query(m.Availability).filter(m.Availability.active).count() == 0


def test_sin_su_base_el_nucleo_dice_que_no_esta_disponible(interno, monkeypatch):  # noqa: F811
    """Con un 500, ms-carga-datos daría por rechazados lotes que están bien."""
    def caida(*_):
        raise OperationalError("select 1", {}, Exception("la base no contesta"))

    monkeypatch.setattr(interno_carga.lotes, "aplicar", caida)
    r = interno.post("/interno/carga/lotes", json=calendario(partido()))
    assert (r.status_code, r.json()["error"]) == (503, "SERVICIO_NO_DISPONIBLE")
