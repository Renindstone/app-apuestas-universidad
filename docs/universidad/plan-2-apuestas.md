# Plan 2: microservicio de Apuestas

> **Para agentes:** usa `superpowers:executing-plans` (o `superpowers:subagent-driven-development`) para seguirlo tarea por tarea. Las casillas marcan el avance.

**Estado:** aprobado por el dueño el 16-12-2026, con las decisiones de la tabla. En marcha.

**Objetivo:** que la apuesta del día, mis apuestas y el rendimiento salgan de un microservicio nuevo con su propia base, y que el núcleo deje de saber de apuestas.

**Arquitectura:** ms-apuestas pide al núcleo las cuotas ya evaluadas, aplica el corte, elige y guarda. Al núcleo le pregunta también quién ganó, y a ms-usuarios, la banca. El modelo estadístico no se toca.

**Tecnologías:** las del plan 1 y APScheduler para las tareas.

**Diseño:** [diseno.md](diseno.md), secciones 7, 8 y 10. Cubre la etapa 2.

## Reglas para todas las tareas

- Valen las del [plan 1](plan-1-usuarios-y-gateway.md): español, errores `{"error", "detalle", "campo"?}`, nada de código compartido entre servicios, nunca subir `.env`, commit y push al final de cada tarea.
- Puerto 8083, solo en la red de Docker. Base `apuestas_db`. En Eureka, `MS-APUESTAS`.
- El usuario sale de `X-Usuario-Id`. Nunca del cuerpo ni de la dirección.
- Las tablas y el código van en español. **Los JSON conservan los nombres en inglés que el panel ya usa** (`pick_of_day`, `value_bets`, `bet_id`…): cambian las direcciones, no las pantallas.
- Corte: cuota de 1,50 a 2,60, probabilidad ≥ 0,60, valor ≥ 0,03, confianza ≥ 0,50, solo mercados de goles. Lista «Con valor»: cuota ≥ 1,20 y probabilidad ≥ 0,60. Límites de pérdida: 5 % de la banca al día y 10 % a la semana.
- Días y horas en hora de Lima; en la base, UTC.

## Decisiones de este plan

El diseño deja estos puntos abiertos. El dueño puede cambiar cualquiera al aprobarlo.

| Decisión | Por qué |
|---|---|
| **El núcleo pierde también la mesa de agentes, las notas de Claude, las capturas, Telegram y MCP** (tarea 8, casi 3.000 líneas) | Ya están apagados y escondidos. Escriben en las tablas que se van: se quedarían rotos. Siguen enteros en el programa principal y en el historial de git |
| El historial empieza de cero | Lo dice el diseño (sección 9). Las recomendaciones copiadas del programa principal se borran de `nucleo_db`; allí siguen |
| El corte se escribe una vez, en `docker-compose.yml`, y lo leen el núcleo y Apuestas | «Evaluar cuota» se queda en el núcleo y también dice «APOSTAR». Con dos copias, podrían contradecirse |
| Dos rutas más que en el diseño: `/corte` y `/recomendaciones/{id}/fallo` | Son dos pantallas que ya existen: «las que pasan el corte» y «por qué falló» |
| Sin ms-usuarios, las apuestas se ven y se registran igual, y la banca sale vacía | Un servicio caído no tumba a otro |
| «Recalcular» deja de mandar `refresh` | El día de hoy ya se calcula en cada visita (unos 2,5 segundos) |

## A qué prestar atención

Casos que el diseño no nombra y que pueden fallarle a una persona. Cada uno tiene su prueba.

1. Cuenta nueva con banca 0: no debe decir «llegaste al límite de pérdida» sin haber perdido nada (tarea 5).
2. Dos personas abren «Hoy» a la vez: una sola apuesta del día y ninguna repetida (tarea 4).
3. El núcleo se apaga a mitad de una liquidación: nada queda a medias y la siguiente vuelta lo completa (tarea 6).
4. Partido aplazado, cancelado o fusionado con otro: la apuesta se anula o se liquida, pero no se queda abierta para siempre (tareas 2 y 6).
5. Pedir «por qué falló» con un número que no toca, o registrar una apuesta a nombre de otro: no se puede (tareas 4 y 5).

## Archivos

```
servicios/ms-apuestas/
  app/config.py        ajustes: base, clave interna, Eureka y corte
  app/modelos.py       tablas recomendacion, apuesta y seleccion
  app/cuentas.py       ganancia, combinadas, CLV y contador. Solo cálculo: ni base ni red
  app/servicios.py     encuentra al núcleo y a ms-usuarios en Eureka y los llama
  app/recomendaciones.py   corte, elección y vistas del día, historial, contador y corte
  app/mias.py          apuestas del usuario, rendimiento y banca
  app/liquidacion.py   pregunta resultados y cierra apuestas
  app/tareas.py        horario
  app/errores.py  app/eureka.py  app/main.py  tests/  Dockerfile  requirements.txt  pytest.ini  README.md
src/apuestas/api/interno_apuestas.py   lo que el núcleo ofrece a Apuestas
src/apuestas/services/combos.py        evaluar combinadas, sacado de captures.py
migrations/versions/*_partido_fusionado.py   *_sin_apuestas.py
```

---

### Tarea 1: el núcleo da las candidatas del día

**Archivos:** crear `src/apuestas/api/interno_apuestas.py` (un `APIRouter` que `app.py` incluye) y `tests/test_interno_apuestas.py`; modificar `services/picks.py`.

**Deja listo:** `picks.candidates(day: date) -> dict` y `GET /interno/candidatas?dia=AAAA-MM-DD` →

```
{"date", "has_odds": bool,
 "matches": [fila que hoy da `picks.generate` + "kickoff_utc", "competition_name", "alerts"],
 "bets": [BetEval.to_dict() + "match_id", "label", "eligible", "goal_market"],   # solo valor > 0
 "props_to_check": [...]}
```

Guarda la previa de cada partido (`predictions.store`), como hoy hace `generate`. No elige nada ni escribe en `pick`.

- [x] **Pruebas que fallan:** `test_candidatas_trae_solo_las_de_valor_positivo`, `test_guarda_la_previa_de_cada_partido`, `test_un_partido_que_falla_no_tumba_el_dia`, `test_sin_cuotas_de_ninguna_casa_lo_dice` (`has_odds` es `False`), `test_dia_mal_escrito_responde_400`, `test_sin_modelo_responde_503`, `test_no_escribe_en_pick`.
- [x] **Implementar** sacando de `picks.generate` el análisis del día a `candidates`; `generate` pasa a usarla, así las pruebas heredadas la siguen comprobando hasta la tarea 8.
- [x] **Comprobar:** pruebas en verde y `candidatas` del próximo sábado con partidos y apuestas, dentro del contenedor.
- [x] **Commit:** «El núcleo da las candidatas del día».

### Tarea 2: el núcleo evalúa, liquida y recuerda los partidos fusionados

**Archivos:** modificar `interno_apuestas.py`, `src/apuestas/ingest/dedupe.py` y `db/models.py`; crear `services/combos.py` y la migración `partido_fusionado`.

**Deja listo:**

- `partido` en todas las respuestas: `{"match_id", "home", "away", "competition", "competition_name", "kickoff_utc", "status"}`.
- `POST /interno/evaluaciones` `{match, market, selection, odds, line?, bookmaker, player?}` → `{"partido", "player_id", "player", "prob": float|null, "ev": float|null}`. `null` si el modelo no conoce ese mercado: se puede registrar igual.
- `POST /interno/evaluaciones/combinada` `{blocks, total_odds}` → `{"prob", "ev", "legs": [{"partido", "market", "selection", "line", "player_id", "player", "odds", "block_odds", "prob"}]}`.
- `POST /interno/liquidaciones` `[{match_id, market, selection, line, player_id}]` (1 a 200) → misma cantidad y mismo orden: `{"match_id", "result": str|null, "closing": {"odds", "source", "at"}|null, "error": str|null}`. `match_id` es el actual si el partido se fusionó.
- `GET /interno/recomendacion-fallida?match_id=&creada_en=` → lo que hoy da `failure.analyze` sin los datos de la apuesta.
- Tabla `partido_fusionado(viejo_id PK, nuevo_id)`.

- [x] **Pruebas que fallan:**

```python
def test_una_apuesta_a_un_partido_fusionado_dos_veces_se_liquida(interno, s):
    # a se une a b, y después b a c
    fusionar(s, a, b); fusionar(s, b, c_terminado_2_1)
    r = interno.post("/interno/liquidaciones", json=[dict(match_id=a.id, market="1x2", selection="home", line=None, player_id=None)])
    assert (r.json()[0]["match_id"], r.json()[0]["result"]) == (c_terminado_2_1.id, "win")

def test_un_partido_que_no_existe_no_frena_a_los_demas(interno): ...    # su fila trae "error"; las otras, resultado
def test_aplazado_o_cancelado_se_anula(interno): ...                    # "void"
def test_liquidaciones_conserva_el_orden_y_la_cantidad(interno): ...
def test_evaluar_dice_que_partido_o_jugador_no_encuentra(interno): ...  # 404
def test_un_mercado_que_el_modelo_no_conoce_se_evalua_sin_probabilidad(interno): ...
```

- [x] **Implementar.** `_merge_matches` apunta la fusión y actualiza las anteriores que llevaban al que desaparece. `combos.py` recibe de `captures.py` `ComboLeg`, `ComboBlock`, `normalize_selection`, `_find_player`, `_leg`, `block_probability`, `combo_summary` y `evaluate_blocks`, sin cambios.
- [x] **Comprobar:** todas las pruebas del núcleo en verde.
- [x] **Commit:** «El núcleo evalúa y liquida apuestas de otro servicio».

### Tarea 3: ms-apuestas arranca, con sus tablas y sus cuentas

**Archivos:** crear `servicios/ms-apuestas/` con `config`, `modelos`, `cuentas`, `servicios`, `errores`, `eureka` y `main` (`/health`); añadir `apuestas-db` y `ms-apuestas` al Compose, y `APUESTAS_DB_CLAVE` a `.env.example`.

**Deja listo:**

- `cuentas.ganancia(resultado: str, importe: float, cuota: float) -> float`, `cuentas.ganancia_combinada(importe, cuota_total, selecciones: list[tuple[str | None, float | None]]) -> tuple[str, float] | None`, `cuentas.necesita_linea(mercado: str) -> bool`, `cuentas.clv(tomada: float, cierre: float) -> float`, `cuentas.contador(filas) -> dict` (los campos de `PickRecord` del panel).
- `servicios.llamar(servicio: str, metodo: str, ruta: str, *, idioma: str | None = None, **datos) -> Any`. Sin respuesta: `ErrorApi(503, "SERVICIO_NO_DISPONIBLE", …)` con el nombre. Un 400 o 404 del otro servicio se devuelve tal cual.
- Tablas:

| Tabla | Columnas |
|---|---|
| `recomendacion` | Las de `pick`, en español y sin clave foránea, más `local`, `visitante`, `liga`, `liga_nombre`, `inicio` y `etiqueta` |
| `apuesta` | `usuario_id`, `recomendacion_id`, partido y sus copias, `casa`, `mercado`, `seleccion`, `linea`, `jugador_id`, `jugador`, `cuota`, `importe`, `probabilidad`, `resultado`, `ganancia`, `cuota_cierre`, `clv`, `notas`, `registrada_en` |
| `seleccion` | `apuesta_id` (con borrado en cascada), `posicion`, partido y sus copias, mercado, línea, jugador, `cuota`, `cuota_bloque`, `probabilidad`, `resultado` |

- [x] **Pruebas que fallan:** se traen a `tests/test_cuentas.py`, con los mismos números, las de ganancia, combinadas y contador de `tests/test_pick_record.py`, `test_combo_bets.py` y `test_auditoria_codigo.py`. Nuevas: `test_sin_clave_interna_responde_403`, `test_si_el_nucleo_no_contesta_responde_503_con_su_nombre`, `test_busca_la_direccion_en_eureka_y_recuerda_la_ultima`.
- [x] **Implementar.** `errores.py` y `eureka.py` se copian de ms-usuarios: los servicios no comparten código. Tiempo de espera al llamar a otro servicio: 2 s para conectar y 25 s para leer, menos que los 30 s del gateway.
- [x] **Corte en un solo sitio:** bloque `x-corte` en el Compose con `APUESTAS_PICK_MIN_ODDS`, `_MAX_ODDS`, `_MIN_PROB`, `_MIN_EV`, `_MIN_CONFIDENCE` y `APUESTAS_VALUE_LIST_MIN_ODDS`, incluido en el núcleo y en ms-apuestas. Son los nombres que el núcleo ya lee.
- [x] **Comprobar:** `up --wait` y `MS-APUESTAS` en Eureka.
- [x] **Commit:** «Microservicio de apuestas: base, cuentas y contenedor».

### Tarea 4: la apuesta del día

**Archivos:** crear `app/recomendaciones.py` y `tests/test_recomendaciones.py`; modificar `main.py`.

**Deja listo:**

- `recomendaciones.calcular(s, dia: date, candidatas: dict, ahora: datetime, idioma: str) -> dict`: guarda, elige y devuelve el informe (`PicksReport` del panel). No llama a la red, para poder probarla.
- `GET /del-dia?dia=` (hoy si falta): de hoy en adelante, calcula; de días pasados, lee la base sin llamar a nadie.
- `GET /historial?dias=60`, `GET /contador`, `GET /corte?dias=60`, `GET /recomendaciones/{id}/fallo`.

- [x] **Pruebas que fallan:** se traen las de `test_qualified_picks.py` y las de elección de `test_auditoria_codigo.py`, cambiando el partido por un JSON de candidatas. Además:

```python
def test_dos_visitas_a_la_vez_eligen_una_sola(api, nucleo):           # dos hilos contra PostgreSQL
    en_paralelo(lambda: api.get("/del-dia", headers=ANA), 2)
    assert contar(Recomendacion, es_del_dia=True) == 1 and sin_repetidas(Recomendacion)

def test_elige_la_de_mas_valor_por_confianza_no_la_mas_probable(): ...
def test_una_liga_a_prueba_o_un_mercado_de_corners_no_se_elige(): ... # eligible=False; goal_market=False
def test_con_el_partido_empezado_ya_no_cambia(): ...
def test_si_pierde_el_valor_se_retira_pero_cuenta_para_los_aciertos(): ...
def test_un_dia_pasado_se_ve_con_el_nucleo_apagado(api, nucleo_caido): ...
def test_hoy_con_el_nucleo_apagado_responde_503(api, nucleo_caido): ...
def test_en_ingles_no_se_guardan_los_motivos_en_ingles(): ...
def test_por_que_fallo_solo_de_una_perdida(api): ...                  # las demás, 404
```

- [x] **Implementar.** Primero se piden las candidatas y después se abre la base: nunca se espera a la red con un bloqueo puesto. Un `pg_advisory_xact_lock` por día evita las repetidas. Al núcleo se le pasa el idioma del panel; los motivos solo se guardan cuando vienen en español. Los cuatro avisos propios (sin apuesta, sin cuotas, retirada, cuál cuenta) se escriben en los dos idiomas.
- [x] **Commit:** «Apuesta del día en el microservicio».

### Tarea 5: mis apuestas, combinadas y rendimiento

**Archivos:** crear `app/mias.py`, `tests/test_mias.py` y `tests/test_rendimiento.py`; modificar `main.py`.

**Deja listo:**

- `POST /mias` (el cuerpo que hoy manda el panel a `/bets`) → 201 `RegisteredBet`. `POST /mias/combinadas` (el de `/combos`) → 201.
- `GET /mias?pendientes=&limite=30` → lista de `UserBet`. `GET /rendimiento?dias=` → `Performance`, con `bankroll: null` si ms-usuarios no responde.

- [x] **Pruebas que fallan:**

```python
@pytest.mark.parametrize("cambio, campo", [({"odds": 1}, "odds"), ({"stake": 0}, "stake"),
                                           ({"market": "ou_goals", "line": None}, "line")])
def test_dice_que_dato_esta_mal(api, cambio, campo): ...              # 400 DATO_INVALIDO, sin llamar al núcleo

def test_nadie_ve_ni_registra_apuestas_de_otro(api):
    api.post("/mias", json=APUESTA | {"usuario_id": 2}, headers=ANA)  # Ana es la 1
    assert len(api.get("/mias", headers=ANA).json()) == 1 and api.get("/mias", headers=LUIS).json() == []

def test_combinada_de_1_o_de_21_selecciones_no_entra(api): ...        # 400
def test_combinada_sin_linea_no_entra(api): ...                       # 400
def test_partido_que_no_existe_responde_404_y_no_guarda_nada(api): ...
def test_se_registra_sin_ms_usuarios_y_la_banca_sale_vacia(api, usuarios_caido): ...
def test_banca_cero_no_avisa_de_limites(api): ...
def test_avisa_al_perder_el_5_por_ciento_en_un_dia_de_lima(api, reloj): ...
def test_mis_apuestas_se_ven_con_el_nucleo_apagado(api, nucleo_caido): ...
```

  Se traen también las cifras de `test_bankroll.py`.
- [x] **Implementar.** La validación va antes de llamar al núcleo. Los nombres de equipos, liga, fecha y jugador se copian de la respuesta del núcleo.
- [x] **`README.md`** de ms-apuestas con el contrato, las tablas, las reglas y cómo probarlo.
- [x] **Commit:** «Mis apuestas y rendimiento en el microservicio».

### Tarea 6: liquidación y tareas

**Archivos:** crear `app/liquidacion.py`, `app/tareas.py`, `tests/test_liquidacion.py` y `tests/test_tareas.py`.

**Deja listo:** `liquidacion.liquidar(s, ahora) -> dict` (`{"recomendaciones", "apuestas", "clv"}`) y `tareas.programar() -> BackgroundScheduler`, que `main` arranca y para.

| Tarea | Cuándo |
|---|---|
| Elegir | 09:00 de Lima, y al arrancar si ya pasaron |
| Volver a mirar | Cada 10 minutos, si un partido de hoy empieza en menos de 80 minutos |
| Liquidar | Cada 30 minutos (a y 20, y a y 50: el núcleo actualiza resultados a y 15, y a y 45) |

- [x] **Pruebas que fallan:** `test_liquida_y_calcula_ganancia_y_clv`, `test_una_combinada_perdida_no_espera_a_los_demas_partidos`, `test_las_retiradas_que_se_anunciaron_tambien_se_liquidan`, `test_si_el_nucleo_cae_en_el_segundo_lote_lo_primero_queda_y_el_resto_sigue_abierto`, `test_un_fallo_en_una_fila_no_frena_a_las_demas`, `test_guarda_el_id_nuevo_de_un_partido_fusionado`, `test_rellena_el_cierre_hasta_21_dias_despues`, `test_liquidar_dos_veces_a_la_vez_no_duplica`, `test_vuelve_a_mirar_solo_si_hay_un_partido_cerca`. Se traen las cifras de `test_clv.py`.
- [x] **Implementar** en lotes de 200, con una transacción por lote. Un fallo de una tarea se anota en el registro y no para el horario. Con dos copias del servicio, el bloqueo de la base evita que una repita a la otra.
- [x] **Commit:** «Las apuestas se liquidan solas».

### Tarea 7: gateway y panel

**Archivos:** modificar `servicios/gateway/app/rutas.py`, sus pruebas y su README; en `web/src`, `lib/types.ts`, `components/hoy/HoyView.tsx`, `components/PickRecord.tsx`, `components/PorQueFallo.tsx`, `components/rendimiento/RendimientoView.tsx`, `components/evaluar/EvaluarView.tsx`, `components/evaluar/Cupon.tsx` y `components/cuenta/MiCuenta.tsx`.

| Antes (`/api/futbol`) | Ahora |
|---|---|
| `GET /picks?day=` | `GET /api/apuestas/del-dia?dia=` |
| `GET /picks/history?days=` · `/picks/record` · `/picks/qualified` | `GET /api/apuestas/historial?dias=` · `/contador` · `/corte` |
| `GET /picks/{id}/failure` | `GET /api/apuestas/recomendaciones/{id}/fallo` |
| `GET` y `POST /bets` · `POST /combos` | `GET` y `POST /api/apuestas/mias` · `POST /api/apuestas/mias/combinadas` |
| `GET /performance?days=` | `GET /api/apuestas/rendimiento?dias=` |
| `PUT /bankroll` | `PUT /api/usuarios/me/banca` `{banca, moneda}` |

Se quedan en el núcleo `odds/evaluate`, `combos/evaluate`, `compare` y `week`.

- [x] **Pruebas que fallan** en el gateway: cada ruta nueva con sesión llega a `MS-APUESTAS` y sin ella da 401; las antiguas dan 404; `/api/apuestas/interno/x` da 403.
- [x] **Panel:** cambiar las direcciones. `Performance.bankroll` y `RegisteredBet.bankroll` pasan a `Bankroll | null`; sin banca se lee «La banca no está disponible ahora» y el resto de la pantalla sigue. La banca se edita en «Mi cuenta» y en «Mis apuestas», y las dos escriben en ms-usuarios. Si Apuestas está apagado, «Hoy» lo dice y «Partidos» funciona. Quitar `Veredicto` de «Hoy»: su ruta desaparece.
- [x] **Comprobar** en el navegador: registrar una apuesta y una combinada, verlas en «Mis apuestas», cambiar la banca; escritorio y celular, claro y oscuro, con cada servicio apagado.
- [x] **Commit:** «El panel usa el microservicio de apuestas».

### Tarea 8: el núcleo deja de saber de apuestas

**Archivos:** en `src/apuestas`, borrar `services/verdict.py`, `ai_notes.py`, `captures.py`, `capture_engines.py`, `capture_reader.py`, `tracker.py`, `mcp_server/` y `bot/`; recortar `services/picks.py`, `queries.py`, `failure.py`, `radar.py`, `sync.py`, `jobs/scheduler.py`, `api/app.py`, `api/i18n.py`, `cli.py`, `config.py` y `db/models.py`; migración `sin_apuestas`. En `web/src`, borrar `components/capturas/`, `app/capturas/`, `hoy/Veredicto.tsx`, `NotaClaude.tsx` y `lib/me.ts`, y sus usos. En `.mcp.json`, quitar el servidor `apuestas`.

- `picks.py` se queda con `local_day_bounds`, `today_local`, `matches_for_day`, `candidates`, `qualifies` y `closing_reference`.
- Se van las tareas `daily_pick`, `closing_odds`, `ai_notes` y `verdict`, y la parte de apuestas de `results`, `lineups`, `post_match` y de «Sincronizar». Las alineaciones y los resultados se siguen descargando.
- La migración borra `pick`, `user_bet`, `user_bet_leg`, `odds_capture`, `pick_review`, `review_vote`, `ai_note` y `app_user` de `nucleo_db`.

- [ ] **Antes de borrar:** `pg_dump` de `nucleo_db` a `var/backups/`.
- [ ] **Prueba que falla:** `test_el_nucleo_no_tiene_tablas_ni_rutas_de_apuestas` (mira `Base.metadata.tables` y `app.routes`).
- [ ] **Borrar**, junto con las pruebas de lo borrado. Las de combinadas, jugadores, radar y fallo se conservan apuntando al código que queda.
- [ ] **Comprobar:** pruebas del núcleo, `ruff`, lint y compilación del panel; `infra/cargar-nucleo.sh` en un proyecto de Docker aparte, porque la copia trae las tablas viejas y la migración tiene que quitarlas.
- [ ] **Commit:** «El núcleo deja de saber de apuestas».

### Tarea 9: prueba completa y documentación

**Archivos:** modificar `infra/probar.sh`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `docs/universidad/estado.md` y `docs/universidad/diseno.md` (las dos rutas nuevas).

- [ ] **`infra/probar.sh`** añade: registrar una apuesta (201) y verla; otra cuenta no la ve; cuota 1 da 400; apagar `nucleo` y comprobar que «mis apuestas» responde y registrar da 503; apagar `ms-apuestas` y comprobar que los partidos responden y `/api/apuestas/mias` da 503; volver a encender y esperar a que funcione.
- [ ] **Documentos:** etapa 2 terminada, lo aprendido y el paso siguiente.
- [ ] **Commit:** «Prueba completa con el microservicio de apuestas».

Al terminar: revisión independiente de toda la etapa y una pasada de arreglos, como en el plan 1.
