# ms-carga-datos · puerto 8082 · base `carga_db`

Descarga resultados, calendario, cuotas, alineaciones y bajas, los guarda como **lotes** y se los entrega al núcleo. Es el único que sale a internet a por datos.

No sabe de equipos ni de partidos: solo baja y entrega. Reconocer que «Man United» y «Manchester United» son el mismo, guardar y entrenar el modelo es del núcleo. Solo atiende a quien manda `X-Clave-Interna`, y todas sus rutas son para ADMIN. Se registra en Eureka como `MS-CARGA-DATOS`.

## Qué pasa si el núcleo está apagado

1. Lo que no depende de él (calendario, resultados y cuotas) se baja una vez, y sus lotes quedan **pendientes** en `carga_db`. Mientras esperen, no se baja otra vez lo mismo.
2. Cada minuto se vuelve a intentar.
3. Cuando el núcleo vuelve, llegan todos, **en el orden en que se descargaron**: el detalle de un partido necesita que el partido ya exista.

Reenviar no repite nada. El núcleo apunta el `id` de cada lote en la misma transacción que sus datos: si se apagó justo antes de contestar, la segunda vez responde «repetido». El `id` es un UUID, así que tampoco se confunden si se borra `carga_db`.

## Contrato

Por el gateway, cada ruta lleva delante `/api/carga`.

| Ruta | Responde |
|---|---|
| `GET /estado` | `{sources: {fdco, bsd: {task, status, finished_at, reason, last_ok}}, lots: {pending, failed}, bsd: {used, limit}}`. `bsd` es `null` sin clave |
| `GET /ejecuciones?pagina=` | `{total, pagina, por_pagina, ejecuciones: [{id, source, task, status, rows, requests, reason, started_at, finished_at}]}` |
| `POST /sincronizaciones` | 202 con el avance. 409 si ya se está descargando o si la anterior terminó bien hace menos de 10 minutos |
| `GET /sincronizaciones/actual` | `{running, step, done_steps, total_steps, error, started_at, finished_at, next_allowed_at}` |

## Lo que le pide al núcleo

| Ruta | Para qué |
|---|---|
| `GET /interno/carga/pendientes?dias=&limite=` | Qué temporadas (`seasons: {fdco, bsd}`) y qué partidos le faltan |
| `POST /interno/carga/lotes` | Entregar un lote `{id, tipo, contenido, creado_en}`. `creado_en` es cuándo se descargó: lo que llega días tarde no pasa por reciente |
| `POST /interno/carga/entrenamiento` | Reentrenar al terminar |

| `tipo` | Contenido | Uno por |
|---|---|---|
| `calendario` | `{competition, seasons: {"2026": [partido]}}` | Competición de BSD |
| `resultados` | `{competition, seasons: {"2026": [fila]}}` | Liga de football-data |
| `cuotas` | `{rows: [fila]}` | Archivo de próximos partidos |
| `detalle` | `{match_id, stats_only, detail}` | Partido |

Los campos de cada uno están en `app/datos.py`. Los entregados se borran a los 7 días. Los que el núcleo rechaza (400), o con los que falla 5 veces, se quedan en `error` para poder mirarlos, y no frenan a los demás.

## Las fuentes

| Fuente | Qué da | Clave |
|---|---|---|
| [football-data.co.uk](https://www.football-data.co.uk) | Resultados, estadísticas y cuotas de 23 ligas | No |
| [Bzzoiro Sports Data](https://sports.bzzoiro.com) (BSD) | Calendario, alineaciones, bajas, árbitros, jugadores y copas | Gratuita, en `APUESTAS_BSD_KEY` |

- **Con educación:** 1,5 segundos como mínimo entre peticiones al mismo sitio, y caché en disco. Lo de un partido terminado no se pide dos veces.
- **Si una fuente dice que no, se para.** Un 401 o un 403 no se reintenta ni se esquiva.
- **Si una falla, las demás siguen.** Sin BSD, las ligas principales continúan con football-data.
- **El cupo de BSD:** como mucho `BSD_MAX_DIA` peticiones al día (1.200). La clave permite 7.500, pero puede compartirla el programa principal. El día de BSD empieza a las 19:00 de Lima.
- **El historial no se baja:** viene de una copia (`infra/cargar-nucleo.sh`). Aquí, 40 partidos recientes como mucho cada vez. Con el núcleo vacío, la primera sincronización trae 4 temporadas de resultados.

## Horario (Lima)

| Tarea | Cuándo | Qué baja |
|---|---|---|
| Resultados | 05:30 | Calendario, resultados, detalle de lo jugado y lo de hoy; después, entrenar |
| Previa | 08:30 | Alineaciones y bajas de los próximos 4 días, y cuotas |
| Alineaciones | A 70, 50, 35, 20 y 10 minutos de cada partido | Solo las que faltan por confirmar |
| Tras el partido | A y 15, y a y 45 | Lo que terminó en las últimas 12 horas |
| Cuotas | Cada 3 horas | Próximos partidos |
| Entregar | Cada minuto | Los lotes en espera |

Si la PC estaba apagada a las 05:30 o a las 08:30, esas dos se hacen al encenderla. Sin internet, si ninguna fuente responde o con el núcleo apagado no se dan por hechas: se reintentan cada 15 minutos. Solo hay una descarga a la vez, también entre dos copias del servicio.

## Tablas

- `ejecucion`: cada descarga, cómo fue y cuántas peticiones gastó. 90 días.
- `lote`: lo descargado, hasta que el núcleo lo recibe.
- `tarea`: última vez que cada tarea diaria terminó bien.
- `sincronizacion`: el avance, para que se vea igual aunque el servicio se reinicie.

## Errores

`{"error": "CODIGO", "detalle": "mensaje", "campo": "pagina"}`. `campo` solo sale cuando el error es de un dato.

| HTTP | Códigos |
|---|---|
| 400 | `DATO_INVALIDO` |
| 401 | `NO_AUTORIZADO` |
| 403 | `NO_INTERNO`, `SIN_PERMISO` |
| 409 | `EN_MARCHA`, `HACE_POCO` |
| 500 | `ERROR_INTERNO` |

## El código

`main.py` (rutas) → `sincronizacion.py` (los pasos y su avance) → `descargas.py` (qué se baja) → `football_data.py` y `bsd.py` (cada fuente) → `cliente.py` (ritmo, caché y reintentos). Aparte: `entrega.py` (al núcleo), `tareas.py` (horario), `candados.py`, `competiciones.py`, `datos.py`, `modelos.py`, `servicios.py`, `fechas.py`, `errores.py`, `eureka.py` y `config.py`.

## Pruebas

Necesitan PostgreSQL, porque los candados dependen de él. Ninguna sale a internet:

```bash
docker run -d --name pruebas-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=pruebas postgres:19
cd servicios/ms-carga-datos && pip install -r requirements.txt pytest && pytest
```
