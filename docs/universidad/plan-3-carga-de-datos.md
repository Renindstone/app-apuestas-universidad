# Plan 3: microservicio de Carga de datos

> **Para agentes:** usa `superpowers:executing-plans` (o `superpowers:subagent-driven-development`) para seguirlo tarea por tarea. Las casillas marcan el avance.

**Estado:** aprobado por el dueño el 16-12-2026, con las decisiones de la tabla. En marcha.

**Objetivo:** que las descargas salgan de un microservicio nuevo con su propia base, y que el núcleo no vuelva a pedir datos a internet, salvo los escudos.

**Arquitectura:** ms-carga-datos descarga, guarda cada descarga como un **lote** y se la entrega al núcleo por HTTP, en orden. Si el núcleo está apagado, los lotes esperan. El núcleo sigue reconociendo equipos, guardando partidos y entrenando el modelo, porque son sus datos.

**Tecnologías:** las de los planes 1 y 2. Nada nuevo.

**Diseño:** [diseno.md](diseno.md), secciones 3, 6, 8, 9 y 10. Cubre la etapa 3.

## Reglas para todas las tareas

- Valen las de los planes [1](plan-1-usuarios-y-gateway.md) y [2](plan-2-apuestas.md): español, errores `{"error", "detalle", "campo"?}`, nada de código compartido entre servicios, nunca subir `.env`, commit y push al final de cada tarea.
- Puerto 8082, solo en la red de Docker. Base `carga_db`. En Eureka, `MS-CARGA-DATOS`. Todas sus rutas son de ADMIN.
- **Una fuente que falla no detiene a las demás.** Un 401 o un 403 no se reintenta ni se esquiva. 1,5 segundos como mínimo entre peticiones al mismo sitio.
- Los errores y los registros nunca llevan la clave de BSD.
- Los JSON internos y los del panel conservan los nombres en inglés que ya se usan.
- Ninguna prueba llama a internet.

## Decisiones de este plan

El diseño deja estos puntos abiertos. El dueño puede cambiar cualquiera al aprobarlo.

| Decisión | Por qué |
|---|---|
| **Tope de 1.200 peticiones al día a BSD** (`BSD_MAX_DIA`) | La clave del `.env` es la del programa principal, que gasta unas 6.000 de las 7.500 en su historial hasta el 23-12-2026 aproximadamente. Al llegar al tope, BSD espera al día siguiente y football-data sigue |
| **El historial no se descarga** | Lo dice el diseño (sección 9): viene de una copia. Solo se baja lo del día y hasta 40 partidos recientes sin detalle |
| Con el núcleo vacío, la primera sincronización baja 4 temporadas de resultados | También está en la sección 9. Sin ellas el modelo se entrena con muy poco. Son unas 90 peticiones a football-data, 3 o 4 minutos |
| Se borran del núcleo FotMob y OddsPapi, además de lo que se muda | FotMob negó el permiso, y el diseño deja fuera OddsPapi. Siguen en el programa principal y en git |
| Desaparece el contenedor `nucleo-worker` | Solo descargaba y entrenaba. El mantenimiento semanal pasa a hacerse con el entrenamiento de los lunes |
| Una tabla más, `sincronizacion` | Para que el avance se vea igual aunque el servicio se reinicie a mitad |
| «Datos» enseña también las últimas descargas y los lotes en espera | Es la parte que mejor demuestra el microservicio en clase |

## A qué prestar atención

Casos que el diseño no nombra y que pueden fallarle a una persona. Cada uno tiene su prueba.

1. El núcleo guarda un lote y se apaga antes de contestar: al reenviarlo no se guarda dos veces (tarea 1).
2. Se borra `carga_db` y se empieza de nuevo: los lotes nuevos no se confunden con los viejos que el núcleo ya recibió (tareas 1 y 3).
3. Un lote que el núcleo rechaza no bloquea a los que vienen detrás (tarea 4).
4. La PC estaba apagada, o sin internet, a las 05:30: se recupera al encender y no se da por hecha sin haber descargado (tarea 5).
5. ms-carga-datos lleva dos días apagado: las alineaciones probables y las bajas viejas dejan de contar como si fueran de hoy (tarea 2).

## Lo que viaja

**Lote:** `{"id": uuid, "tipo", "contenido"}`. El `id` es un UUID, no un número: aunque se borre la base, no se repite.

| `tipo` | `contenido` | Uno por |
|---|---|---|
| `calendario` | `{"competition", "seasons": {"2026": [partido]}}` | Competición de BSD |
| `resultados` | `{"competition", "seasons": {"2026": [fila]}}` | Liga de football-data |
| `cuotas` | `{"rows": [fila]}` | Archivo de próximos partidos |
| `detalle` | `{"match_id", "stats_only", "detail"}` | Partido |

- **`partido`**: los campos de `FMMatch`, con `id` en lugar de `fotmob_id`.
- **`fila`**: los de `FDRow`.
- **`detail`**: los de `FMDetails`, con `id` y `team_id` en lugar de `fotmob_id` y `team_fotmob_id`.

Medido el 16-12-2026: el lote de resultados de la Premier pesa 1 MB, y el de las 14 ligas principales, 13 MB en total. Los entregados se borran a los 7 días.

## Archivos

```
servicios/ms-carga-datos/
  app/config.py         base, clave interna, Eureka, clave y tope de BSD
  app/modelos.py        tablas ejecucion, lote, tarea y sincronizacion
  app/competiciones.py  identificadores de cada liga en las fuentes
  app/cliente.py        descargas con ritmo, caché en disco y reintentos
  app/football_data.py  app/bsd.py   las dos fuentes
  app/descargas.py      qué se baja y en qué orden; cada descarga, una ejecución y sus lotes
  app/entrega.py        manda los lotes pendientes al núcleo, en orden
  app/sincronizacion.py la de «Sincronizar» y las diarias, con su avance
  app/tareas.py         horario y recuperación de lo que no corrió
  app/servicios.py  app/fechas.py  app/errores.py  app/eureka.py  app/main.py
  tests/  Dockerfile  requirements.txt  pytest.ini  README.md
src/apuestas/ingest/lotes.py         guardar un lote en la base del núcleo
src/apuestas/api/interno_carga.py    lo que el núcleo ofrece a Carga de datos
migrations/versions/*_lote_recibido.py   *_sin_descargas.py
```

---

### Tarea 1: el núcleo recibe lotes

**Archivos:** crear `src/apuestas/ingest/lotes.py`, `src/apuestas/api/interno_carga.py`, `tests/test_lotes.py` y la migración `lote_recibido`; modificar `db/models.py` y `api/app.py`.

**Deja listo:**

- `lotes.aplicar(s: Session, lote: Lote) -> int`: filas guardadas. `Lote` y sus contenidos son modelos de Pydantic.
- `POST /interno/carga/lotes` con un lote → `{"rows": int, "repeated": bool}`. 400 si el contenido no es válido.
- Tabla `lote_recibido(id UUID PK, tipo, recibido_en)`. Se escribe en la misma transacción que los datos.

- [x] **Pruebas que fallan:**

```python
def test_un_lote_repetido_no_se_guarda_dos_veces(interno, s):
    lote = lote_de_resultados("EPL", [fila("Man United", "Chelsea", 2, 1)])
    assert interno.post("/interno/carga/lotes", json=lote).json() == {"rows": 1, "repeated": False}
    assert interno.post("/interno/carga/lotes", json=lote).json() == {"rows": 0, "repeated": True}
    assert contar(s, m.Match) == 1 and contar(s, m.OddsSnapshot) == 2

def test_si_falla_a_mitad_no_queda_nada_ni_se_da_por_recibido(interno, s, monkeypatch): ...
def test_dos_envios_a_la_vez_del_mismo_lote(interno): ...                 # PostgreSQL: uno guarda, el otro «repeated»
def test_calendario_reconoce_los_equipos_de_football_data(interno, s): ...  # sin partidos repetidos, con los nombres completos
def test_detalle_guarda_alineacion_bajas_y_estadisticas(interno, s): ...
def test_detalle_de_un_partido_fusionado_va_al_que_quedo(interno, s): ...
def test_detalle_de_un_partido_que_ya_no_existe_responde_400(interno): ...
def test_cuotas_crea_los_proximos_que_faltan_y_mueve_los_aplazados(interno, s): ...
def test_un_tipo_o_una_competicion_que_no_existen_responden_400(interno): ...
```

- [x] **Implementar** moviendo de `pipeline.py` lo que guarda, sin cambiarlo: el cuerpo de `sync_leagues` (aprende los equipos con todas las temporadas del lote antes de guardar), `_apply_fd_row`, `_create_fd_match`, el de `sync_upcoming_odds` y `store.apply_details`. `pipeline.py` pasa a llamar a `lotes.py`, así las pruebas heredadas lo siguen comprobando hasta la tarea 7.
- [x] **Comprobar:** pruebas del núcleo en verde y migración en PostgreSQL.
- [x] **Commit:** «El núcleo recibe datos por lotes».

### Tarea 2: el núcleo dice qué falta y entrena

**Archivos:** modificar `interno_carga.py`, `services/picks.py` y `services/queries.py`; crear `tests/test_interno_carga.py`.

**Deja listo:**

- `GET /interno/carga/pendientes?dias=4&limite=40` →

```
{"seasons": [2026],                      # la actual; con el núcleo sin resultados, también las 3 anteriores
 "upcoming": [P], "played": [P], "lineups": [P]}
P = {"match_id", "bsd_id", "kickoff_utc", "stats_only", "known": partido | null}
```

  `upcoming`: empiezan en `dias` días. `played`: jugados hace más de 3 horas, sin detalle o con uno anterior al final, del más nuevo al más viejo. `lineups`: empiezan en menos de 75 minutos, sin alineación confirmada. `known` evita volver a pedir un partido que ya tiene resultado.
- `POST /interno/carga/entrenamiento` → `{"model_as_of", "merged_teams", "archived"}`. Une los equipos repetidos, entrena, guarda los ratings, baja los escudos de los próximos 10 días y, los lunes, hace el mantenimiento de temporadas. 409 si ya hay uno en marcha.

- [x] **Pruebas que fallan:** `test_pendientes_separa_proximos_jugados_y_alineaciones`, `test_las_copas_menores_van_solo_con_estadisticas`, `test_known_lleva_el_resultado_que_ya_se_sabe`, `test_con_el_nucleo_vacio_pide_cuatro_temporadas`, `test_entrenar_une_equipos_y_actualiza_el_modelo`, `test_entrenar_dos_veces_a_la_vez_responde_409`, `test_el_mantenimiento_solo_los_lunes`, `test_sin_partidos_para_entrenar_responde_400`, `test_las_alineaciones_viejas_caducan_aunque_nadie_descargue` (a las 48 horas; las bajas, a los 7 días).
- [x] **Implementar.** La caducidad (`store.expire_stale`) pasa a hacerse al calcular las candidatas del día, que ms-apuestas pide a diario: así no depende de que ms-carga-datos esté encendido.
- [x] **Comprobar** dentro del contenedor: medido hoy, unir equipos tarda 2 segundos y entrenar, 3.
- [x] **Commit:** «El núcleo dice qué datos faltan y entrena cuando se lo piden».

### Tarea 3: ms-carga-datos arranca, con sus fuentes

**Archivos:** crear `servicios/ms-carga-datos/` con `config`, `modelos`, `competiciones`, `cliente`, `football_data`, `bsd`, `servicios`, `fechas`, `errores`, `eureka` y `main` (`/health`); añadir `carga-db`, `ms-carga-datos` y su volumen de caché al Compose, y `CARGA_DB_CLAVE` y `BSD_MAX_DIA` a `.env.example`.

**Deja listo:**

- `cliente.descargar(url, *, params=None, headers=None, caduca: float | None) -> bytes` y `cliente.json(...)`. `caduca=None` guarda para siempre y `0` no usa la caché. Errores: `FuenteBloqueada` (401, 403), `FuenteCaida` (no conecta; no se reintenta en 30 minutos), `CupoAgotado`.
- `football_data.temporada(liga, año)`, `football_data.liga_extra(liga, años)`, `football_data.proximos()` → filas.
- `bsd.calendario(competicion, año)` → partidos. `bsd.detalle(bsd_id, conocido, solo_estadisticas)` → detalle.
- Tablas:

| Tabla | Columnas |
|---|---|
| `ejecucion` | `fuente`, `tarea`, `inicio`, `fin`, `estado` (`en_curso`, `ok`, `error`), `filas`, `peticiones`, `error` |
| `lote` | `id` (UUID), `orden` (número que crece), `ejecucion_id`, `tipo`, `contenido`, `estado` (`pendiente`, `entregado`, `error`), `intentos`, `error`, `creado_en`, `entregado_en` |
| `tarea` | `nombre`, `ultimo_exito` |
| `sincronizacion` | `origen` (`manual`, `diaria`), `inicio`, `fin`, `paso`, `hechos`, `total`, `error` |

- [ ] **Pruebas que fallan:** se traen, con los mismos datos, las de lectura de `tests/test_ingest_parsing.py`, `test_bsd.py`, `test_http_breaker.py`, `test_calendario.py` y las de competiciones de `test_ligas_completas.py`. Nuevas:

```python
def test_un_suplente_sin_identificar_se_deja_fuera(): ...
def test_la_clave_de_bsd_nunca_sale_en_un_error(): ...
def test_un_403_no_se_reintenta(red): ...                       # una sola petición y FuenteBloqueada
def test_lo_que_sale_de_la_cache_no_gasta_cupo(red): ...
def test_al_llegar_al_tope_bsd_espera_y_football_data_sigue(red, reloj): ...
def test_el_tope_se_renueva_a_las_00_00_utc(red, reloj): ...    # las 19:00 de Lima
def test_las_competiciones_son_las_del_nucleo(): ...            # mismos códigos e identificadores que core/competitions.py
```

- [ ] **Implementar** copiando `football_data.py`, `bsd.py` y `http.py`, con sus clases sin nombres de FotMob. El cupo se cuenta con `ejecucion.peticiones` del día UTC. La última prueba lee el archivo del núcleo del repositorio: los servicios no comparten código, pero si una liga cambia en un lado, la prueba avisa.
- [ ] **Comprobar:** `up --wait` y `MS-CARGA-DATOS` en Eureka.
- [ ] **Commit:** «Microservicio de carga de datos: fuentes, base y contenedor».

### Tarea 4: descargar y entregar

**Archivos:** crear `app/descargas.py`, `app/entrega.py`, `tests/test_descargas.py` y `tests/test_entrega.py`.

**Deja listo:**

- `descargas.calendarios(años)`, `resultados(años)`, `cuotas()`, `detalles(partidos, caduca)`. Cada una abre su `ejecucion`, guarda sus lotes y devuelve las filas. No hablan con el núcleo.
- `entrega.entregar() -> dict` (`{"entregados", "rechazados", "pendientes"}`).

- [ ] **Pruebas que fallan:**

```python
def test_el_nucleo_apagado_deja_los_lotes_en_espera_y_luego_llegan_en_orden(nucleo):
    descargas.resultados([2026]); nucleo.caido = True
    assert entrega.entregar() == {"entregados": 0, "rechazados": 0, "pendientes": N_LIGAS}
    nucleo.caido = False
    assert entrega.entregar()["entregados"] == N_LIGAS and nucleo.recibidos == ordenados(nucleo.recibidos)

def test_un_lote_rechazado_no_bloquea_a_los_demas(nucleo): ...     # 400: estado «error», con el motivo, y sigue
def test_si_no_se_sabe_si_llego_se_reenvia_el_mismo_id(nucleo): ... # se corta la conexión al contestar
def test_dos_copias_del_servicio_no_entregan_a_la_vez(): ...
def test_una_liga_que_falla_no_detiene_a_las_demas(): ...          # su ejecución en «error»; las otras, «ok»
def test_un_partido_que_falla_no_detiene_a_los_demas(): ...
def test_un_lote_vacio_no_se_crea(): ...
def test_los_entregados_se_borran_a_los_7_dias_y_los_de_error_se_quedan(reloj): ...
def test_sin_clave_de_bsd_solo_se_baja_football_data(): ...
```

- [ ] **Implementar.** Se entrega al terminar cada descarga y, si queda algo, cada minuto. Un candado de PostgreSQL evita que dos copias entreguen a la vez. Al primer fallo de conexión se para: el orden importa, porque un detalle necesita que su partido exista. Tiempo de espera por lote: 120 segundos.
- [ ] **Commit:** «Las descargas se guardan como lotes y se entregan al núcleo».

### Tarea 5: sincronizar, horario y rutas

**Archivos:** crear `app/sincronizacion.py`, `app/tareas.py`, `tests/test_sincronizacion.py`, `tests/test_tareas.py` y `README.md`; modificar `main.py`.

**Deja listo** (ADMIN; el gateway les pone delante `/api/carga`):

| Ruta | Responde |
|---|---|
| `GET /estado` | `{"sources": {fuente: {task, finished_at, status, reason, last_ok}}, "lots": {"pending", "failed"}, "bsd": {"used", "limit"} \| null}`. `bsd` es `null` sin clave |
| `GET /ejecuciones?pagina=` | `{total, pagina, por_pagina, ejecuciones}`, 20 por página, la última primero |
| `POST /sincronizaciones` | 202 con el avance. 409 si hay otra descarga en marcha o hace menos de 10 minutos de la anterior |
| `GET /sincronizaciones/actual` | El `SyncStatus` que el panel ya entiende |

| Tarea | Cuándo (hora de Lima) | Qué baja |
|---|---|---|
| Resultados | 05:30 | Calendario, resultados, detalle de lo jugado y lo de hoy; después, entrenar |
| Previa | 08:30 | Próximos 4 días y cuotas |
| Alineaciones | A 70, 50, 35, 20 y 10 minutos de cada partido | Solo los que aún no la tienen confirmada |
| Después del partido | A y 15, y a y 45 | Lo terminado en las últimas 12 horas |
| Cuotas | Cada 3 horas | Archivo de próximos partidos |

- [ ] **Pruebas que fallan:** se traen las de `tests/test_sync.py` y `test_scheduler.py`. Nuevas: `test_dos_personas_pulsan_sincronizar_a_la_vez` (un 202 y un 409), `test_si_se_reinicia_a_mitad_se_ve_interrumpida_y_se_puede_repetir`, `test_si_el_nucleo_cae_la_sincronizacion_lo_dice_y_los_lotes_quedan`, `test_un_apostador_no_entra_ni_llamando_al_servicio`, `test_sin_internet_la_tarea_no_se_da_por_hecha`, `test_lo_que_no_corrio_con_la_pc_apagada_se_recupera_al_arrancar`, `test_los_pasos_salen_en_el_idioma_del_panel`.
- [ ] **Implementar.** Una sola descarga a la vez, manual o programada, con un candado de PostgreSQL. Si el candado está libre y la última sincronización no tiene `fin`, es que se interrumpió. Las reglas de las alineaciones (`lineup_due`) y de la recuperación (`missed_jobs`) se copian tal como están.
- [ ] **`README.md`** con el contrato, los lotes, las tablas, el cupo y cómo probarlo.
- [ ] **Commit:** «Sincronizar y horario en el microservicio de carga».

### Tarea 6: gateway y panel

**Archivos:** modificar `servicios/gateway/app/rutas.py`, sus pruebas y su README; `web/src/components/datos/DatosView.tsx` y `web/src/lib/types.ts`.

| Antes | Ahora |
|---|---|
| `GET` y `POST /api/futbol/sync` | `GET /api/carga/sincronizaciones/actual` y `POST /api/carga/sincronizaciones` |
| Las fuentes, de `GET /api/futbol/status` | `GET /api/carga/estado` |
| | `GET /api/carga/ejecuciones?pagina=` |

`GET /api/futbol/status` se queda en el núcleo con las cifras de la base y la fecha del modelo, para el ADMIN.

- [ ] **Pruebas que fallan** en el gateway: las cuatro rutas llegan a `MS-CARGA-DATOS` con una cuenta ADMIN, dan 403 a un apostador y 401 sin sesión; `/api/futbol/sync` da 404.
- [ ] **Panel:** «Datos» pide cada parte a su servicio, y si uno está apagado se ve el resto. Añade los lotes en espera, las peticiones a BSD de hoy y «Últimas descargas», con páginas. En el celular, cada descarga es una ficha.
- [ ] **Comprobar** en el navegador, en claro y oscuro: sincronizar de verdad; apagar el núcleo a mitad, ver los lotes en espera, encenderlo y ver cómo llegan.
- [ ] **Commit:** «Datos usa el microservicio de carga».

### Tarea 7: el núcleo deja de descargar

**Archivos:** en `src/apuestas`, borrar `ingest/football_data.py`, `bsd.py`, `fotmob.py`, `oddspapi.py`, `pipeline.py`, `services/sync.py` y `jobs/`; recortar `cli.py`, `config.py`, `api/app.py`, `api/i18n.py`, `services/queries.py` e `ingest/store.py`; migración `sin_descargas`. Modificar `infra/docker-compose.yml` e `infra/cargar-nucleo.sh`.

- Se quedan `ingest/store.py`, `dedupe.py`, `lotes.py` y `http.py`, este solo para los escudos, que son públicos y no usan la clave.
- La migración borra `ingestion_run`. La clave de BSD sale del núcleo y pasa a ms-carga-datos.

- [ ] **Antes de borrar:** `pg_dump` de `nucleo_db` a `var/backups/`.
- [ ] **Prueba que falla:** `test_el_nucleo_no_descarga`: ni rutas `/sync`, ni tabla `ingestion_run`, ni un módulo que pida a otra dirección que no sea la de los escudos.
- [ ] **Borrar**, junto con las pruebas de lo borrado. Las de guardar (`test_store`, `test_dedupe`, `test_selecciones` y las que crean partidos con las fuentes) se conservan, entrando por `lotes.aplicar`.
- [ ] **Comprobar:** pruebas del núcleo, `ruff`, y en un proyecto de Docker aparte: cargar una copia, y empezar con el núcleo vacío y sincronizar.
- [ ] **Commit:** «El núcleo deja de descargar datos».

### Tarea 8: prueba completa y documentación

**Archivos:** modificar `infra/probar.sh`, `README.md`, `AGENTS.md`, `docs/universidad/estado.md` y `docs/universidad/diseno.md` (la tabla nueva y las rutas).

- [ ] **`infra/probar.sh`** añade: el estado de la carga da 403 a un apostador y 200 al ADMIN; apagar `ms-carga-datos` y comprobar que los partidos, la apuesta del día y mis apuestas responden y que su estado da 503; volver a encenderlo. No sincroniza: tardaría minutos y gastaría cupo.
- [ ] **Documentos:** etapa 3 terminada, los tres microservicios hechos y qué queda para el cierre.
- [ ] **Commit:** «Prueba completa con los tres microservicios».

Al terminar: revisión independiente de toda la etapa y una pasada de arreglos, como en los planes 1 y 2.
