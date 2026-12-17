# ms-apuestas · puerto 8083 · base `apuestas_db`

Elige la apuesta del día, guarda las apuestas de cada usuario, las liquida cuando termina el partido y calcula su rendimiento.

No tiene modelo ni datos de partidos: se los pide al núcleo. Tampoco sabe quién es nadie: el usuario llega en `X-Usuario-Id`, que pone el gateway, y la banca se la pide a ms-usuarios. Solo atiende a quien manda `X-Clave-Interna`. Se registra en Eureka como `MS-APUESTAS`, y por Eureka encuentra a los otros.

## Contrato

Por el gateway, cada ruta lleva delante `/api/apuestas`. Todas piden sesión.

| Ruta | Recibe | Responde |
|---|---|---|
| `GET /del-dia?dia=` | Día; sin él, hoy en Lima | `{date, pick_of_day, value_bets, props_to_check, matches, notes}`. Un día pasado sale de la base, sin `props_to_check`, `matches` ni `notes` |
| `GET /contador` | | Aciertos de la apuesta del día desde el principio |
| `GET /historial?dias=60` | | Apuestas del día liquidadas: ganancia, acierto y las 10 últimas |
| `GET /corte?dias=60` | | `{record, picks}`: todas las que pasaron el corte |
| `GET /recomendaciones/{id}/fallo` | | Qué se salió de lo esperado en una apuesta del día perdida; 404 si no lo es |
| `POST /mias` | `match, market, selection, odds, stake`, y si hacen falta `line, bookmaker, player, notes` | 201 con la apuesta y `bankroll` |
| `POST /mias/combinadas` | `blocks: [{match, odds?, legs: [{market, selection, line?, player?, odds?}]}], total_odds, stake, bookmaker, notes` | 201, igual |
| `GET /mias?pendientes=&limite=30` | | Las apuestas de quien pregunta, la última primero. Las combinadas llevan `legs` |
| `GET /rendimiento?dias=` | | Ganancia total y por mercado, liga, casa y cuota, y `bankroll` |

Los JSON usan los nombres en inglés que el panel ya tenía. `bankroll` es `null` si ms-usuarios no responde: lo demás sigue funcionando.

### Mercados que se pueden registrar

El núcleo rechaza con 400 lo que no sabría liquidar. Acepta también «local», «empate», «visitante», «más», «menos» y «sí».

| `market` | `selection` | Línea |
|---|---|---|
| `1x2`, `1x2_<dato>` | `home`, `draw`, `away` | No |
| `dc` | `1x`, `x2`, `12` | No |
| `dnb` | `home`, `away` | No |
| `btts` | `yes`, `no` | No |
| `ah`, `ah_<dato>` (hándicap asiático) | `home`, `away` | Sí |
| `eh` (hándicap de 3 vías; la línea es la del local) | `home`, `draw`, `away` | Sí |
| `ou_goals`, `ou_<dato>`, y con `_home` o `_away` para un solo equipo | `over`, `under` | Sí |
| `player_shots`, `player_sot`, `player_fouls` | `over`, `under` | 0,5 si falta |
| `player_goal`, `player_assist`, `player_goal_assist` | `yes`, `no`, `over`, `under` | 0,5 si falta |
| `player_card` | `yes`, `no` | No |

`<dato>` es `shots`, `sot`, `corners`, `cards`, `fouls` u `offsides`. Los de jugador necesitan `player`.

## El corte

Lo que tiene que cumplir una cuota para poder ser la apuesta del día. Está escrito una sola vez, en `x-corte` de `infra/docker-compose.yml`, porque el núcleo también lo usa en «Evaluar cuota».

| Qué | Cuánto |
|---|---|
| Cuota | De 1,50 a 2,60 |
| Probabilidad | 60 % o más |
| Valor esperado | 3 % o más |
| Confianza | 0,50 o más |
| Mercado | Solo de goles |

Entre las que lo pasan gana la de más **valor × confianza**. Si no pasa ninguna, ese día no hay apuesta. El modelo **no le gana a las casas**: el corte es prudencia, no una garantía.

## Reglas

| Regla | Detalle |
|---|---|
| Una por día | Durante el día la elegida puede cambiar. Para los aciertos cuenta una sola: la que llegó a tener más puntos, aunque luego se retirara |
| Lo anunciado no cambia | Los aciertos usan la cuota que se vio la primera vez que pasó el corte |
| Partido empezado | La apuesta del día ya no se cambia |
| Dos visitas a la vez | Un bloqueo de PostgreSQL por día evita que se elijan dos |
| Registrar | Cuota mayor que 1, importe mayor que 0, línea en hándicaps y Más/Menos, y de 2 a 20 selecciones en una combinada |
| Límites de pérdida | Se avisa al perder el 5 % de la banca en un día o el 10 % en una semana |

## Tareas

| Tarea | Cuándo (hora de Lima) |
|---|---|
| Elegir la apuesta del día | 09:00, y al arrancar si ya pasaron. Si el núcleo no responde, se reintenta cada 10 minutos |
| Volver a mirar, por si cambian las alineaciones | Cada 10 minutos, si un partido de hoy empieza en menos de 80 |
| Liquidar | A y 20, y a y 50 de cada hora |

## Lo que pide a los demás

| Servicio | Ruta | Para qué |
|---|---|---|
| Núcleo | `GET /interno/candidatas?dia=` | Cuotas con valor ya evaluadas |
| Núcleo | `POST /interno/evaluaciones` y `/interno/evaluaciones/combinada` | Comprobar el partido y calcular la probabilidad de lo que se registra |
| Núcleo | `POST /interno/liquidaciones` | Resultado y cuota de cierre, hasta 200 por petición |
| Núcleo | `GET /interno/recomendacion-fallida` | «Por qué falló» |
| ms-usuarios | `GET /interno/usuarios/{id}` | Banca y moneda |

Si el núcleo está apagado, se siguen viendo las apuestas, el rendimiento y los días pasados. Registrar y la apuesta de hoy responden 503.

## Tablas

- `recomendacion`: lo que propuso el sistema.
- `apuesta`: lo que registró cada usuario. En una combinada, el partido es el que termina último.
- `seleccion`: cada parte de una combinada.

Guardan el número del usuario y del partido sin clave foránea, porque son de otros servicios, y una copia del nombre de los equipos, la liga y la fecha. Al liquidar se mandan también los equipos y la hora: si el núcleo se recargó con otra copia y ese número es ahora de otro partido, lo busca por ellos.

## Errores

`{"error": "CODIGO", "detalle": "mensaje", "campo": "odds"}`. `campo` solo sale cuando el error es de un dato.

| HTTP | Códigos |
|---|---|
| 400 | `DATO_INVALIDO` |
| 401 | `NO_AUTORIZADO` |
| 403 | `NO_INTERNO` |
| 404 | `NO_ENCONTRADO` |
| 500 | `ERROR_INTERNO` |
| 503 | `SERVICIO_NO_DISPONIBLE`; el detalle dice cuál |

## El código

`main.py` (rutas) → `recomendaciones.py`, `mias.py` y `liquidacion.py` (reglas) → `modelos.py` (tablas). Aparte: `cuentas.py` (solo cálculo), `servicios.py` (encontrar y llamar a los otros), `tareas.py` (horario), `fechas.py`, `errores.py`, `eureka.py` y `config.py`.

## Pruebas

Necesitan PostgreSQL, porque los bloqueos dependen de él:

```bash
docker run -d --name pruebas-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=pruebas postgres:19
cd servicios/ms-apuestas && pip install -r requirements.txt pytest && pytest
```
