# Guía para agentes de IA: proyecto universitario

Rama `universidad/tres-microservicios` del repositorio `Renindstone/app-apuestas-universidad`. Léela entera antes de tocar nada.

## Qué es

El programa **Popepo-Bet** (análisis de apuestas de fútbol, en Python) con tres de sus partes separadas en microservicios, para un curso universitario. **Es un proyecto aparte del principal**: lo que se hace aquí no se lleva a `Renindstone/Popepo-Bet`, y allí no se sube nada de esto.

## Qué leer

| Documento | Para qué |
|---|---|
| [`docs/universidad/estado.md`](docs/universidad/estado.md) | **Siempre, lo primero.** En qué etapa está, qué decidió el dueño y qué sigue |
| [`docs/universidad/diseno.md`](docs/universidad/diseno.md) | **Siempre.** Servicios, rutas, tablas, reglas, JWT y orden de trabajo |
| [`docs/universidad/demostracion.md`](docs/universidad/demostracion.md) | Si cambia algo que se ve en el panel: guion y capturas para la clase |
| `docs/universidad/plan-*.md` | Solo si quieres saber por qué algo se hizo así. Los tres están **terminados: no los ejecutes** |
| `servicios/<servicio>/README.md` | El contrato de cada servicio: rutas, reglas, tablas y errores. Léelo antes de tocarlo |
| [`docs/es/arquitectura.md`](docs/es/arquitectura.md), [`docs/es/modelos.md`](docs/es/modelos.md), [`docs/es/fuentes.md`](docs/es/fuentes.md) | Cómo funciona el núcleo, heredado del programa principal |
| [`web/AGENTS.md`](web/AGENTS.md) | Antes de tocar el panel: Next.js 16 cambió cosas |

**Ojo con lo heredado.** Todo lo que hay en `docs/` fuera de `docs/universidad/`, `README.es.md`, `CHANGELOG.md` y `scripts/` viene del programa principal. Sirve de contexto, pero sus instrucciones de instalación, servicios y publicación **no valen aquí**. Hablan además de cosas que en esta rama **ya no existen**: capturas, mesa de apostadores, notas de Claude, Telegram, MCP, FotMob, OddsPapi, `apuestas worker`, `apuestas ingest` y `apuestas picks`. En `docs/es/arquitectura.md` y `docs/es/fuentes.md`, lo que se dice de las descargas y del *worker* vale para ms-carga-datos, no para el núcleo: gana su README.

## Las otras ramas del repositorio

`universidad/microservicios`, `universidad/simplificacion` y `universidad/codigo-completo` son la entrega anterior: 9 microservicios en Java, hechos por un equipo de 3 personas. **No se tocan.** Sirven de modelo para el gateway (`servicios/renzo/api-gateway`) y los usuarios (`servicios/renzo/ms-usuarios`).

## En una imagen

```
Panel :8090 → Gateway :8080 (JWT, roles, rutas)
                ├─ ms-usuarios     :8081  usuarios_db
                ├─ ms-carga-datos  :8082  carga_db      (solo ADMIN)
                ├─ ms-apuestas     :8083  apuestas_db
                └─ núcleo          :8084  nucleo_db     (src/apuestas: partidos, modelo, sorpresas)
Eureka :8761: todos se registran ahí y el gateway los encuentra por su nombre
```

## Reglas que no se rompen

1. **No se programa lo que el dueño no aprobó.** Mira el estado del diseño en `docs/universidad/estado.md`.
2. **Una base de datos por servicio.** Un servicio nunca lee ni escribe la de otro: se lo pide por HTTP.
3. **Solo son tres microservicios**: Usuarios, Carga de datos y Apuestas. No separes más partes sin que lo pida el dueño.
4. **Los servicios no comparten código** entre sí ni con el núcleo.
5. **Solo el gateway valida el JWT.** Los servicios leen `X-Usuario-Id` y `X-Usuario-Rol`, y rechazan lo que llegue sin `X-Clave-Interna`. El usuario nunca se toma del cuerpo de la petición.
6. **Las rutas `/interno/**` no salen del gateway.**
7. **El repositorio es público.** Nunca subas `.env`, `var/`, copias de bases de datos, claves ni datos personales. Cada clave nueva va en `.env.example` sin valor.
8. **No esquives protecciones anti-bots**, y respeta los cupos: BSD permite 7.500 peticiones al día por clave, compartidas con el programa principal.
9. **Honestidad:** el modelo no le gana a las casas de apuestas. No lo presentes como si lo hiciera ni hables de apuestas seguras.
10. **No detengas ni modifiques el programa principal.** Corre en la misma PC, en los puertos 3000, 8000 y 5433, desde la carpeta `Popepo-Bet`.

## Con quién trabajas

El dueño vive en Perú y escribe en español: respóndele en español sencillo. **No programa aquí: la IA escribe, prueba, documenta y sube.** Él decide qué se construye, y tiene que poder explicarlo en clase: prefiere el código corto y claro al ingenioso, y explica el porqué en los `README.md`.

## Cómo trabajar

1. Lee el estado y el diseño.
2. Escribe código, comentarios, documentación y commits en español.
3. Con cada lógica nueva, su prueba. Ejecuta las del servicio que tocas y las del núcleo si lo cambiaste.
4. Si cambia una ruta o un JSON, actualiza el `README.md` del servicio en el mismo commit.
5. Actualiza `docs/universidad/estado.md`.
6. Commit y `git push` a `origin universidad/tres-microservicios`. El remoto `principal` es solo para leer: **nunca hagas push ahí**.

## Comandos

Todo desde la raíz, en Git Bash. En la PC del dueño, primero el PATH de Docker:

```bash
export PATH="$(cygpath -u "$LOCALAPPDATA")/Programs/DockerDesktop/resources/bin:$PATH"
DC="docker compose -f infra/docker-compose.yml --env-file .env"
$DC up -d --build --wait            # encender todo; con un nombre al final, solo ese servicio
$DC ps                              # qué está encendido
$DC logs --tail 50 gateway          # registros de un servicio
infra/probar.sh                     # prueba completa con todo encendido
```

Si dice `failed to connect to the docker API`, Docker Desktop está cerrado: al reiniciar la PC no se abre solo. Ábrelo y los contenedores vuelven por sí mismos.

**Cambiaste código:** los contenedores llevan una copia, así que hay que reconstruir el servicio (`$DC up -d --build --wait ms-apuestas`). Para el panel es más cómodo el modo desarrollo: `$DC stop panel` y `cd web && npm run dev -- -p 8090`; al terminar, `$DC up -d --build --wait panel`. Tiene que ser el 8090: el gateway rechaza cualquier otra dirección, y el 3000 es del programa principal.

Pruebas, con un entorno de Python 3.14 en `.venv` (`pip install -e ".[dev]"` y los `requirements.txt` de cada servicio):

| Qué | Cómo |
|---|---|
| ms-usuarios | `cd servicios/ms-usuarios && ../../.venv/Scripts/python -m pytest` |
| ms-apuestas | `cd servicios/ms-apuestas && ../../.venv/Scripts/python -m pytest` |
| ms-carga-datos | `cd servicios/ms-carga-datos && ../../.venv/Scripts/python -m pytest` |
| gateway | `cd servicios/gateway && ../../.venv/Scripts/python -m pytest` |
| Núcleo | `.venv/Scripts/python -m pytest`, con `APUESTAS_DATABASE_URL` apuntando a un PostgreSQL de pruebas, **nunca al 5433** |
| Panel | `cd web && npm test && npm run lint && npm run build` |

Las de los tres microservicios y algunas del núcleo necesitan ese PostgreSQL de pruebas. Si ya existe, `docker start pruebas-db`. Si no, se crea una vez con `docker run -d --name pruebas-db -e POSTGRES_PASSWORD=pruebas -p 127.0.0.1:55432:5432 postgres:19`; la del núcleo es `postgresql+psycopg://postgres:pruebas@127.0.0.1:55432/nucleo_pruebas` (créala y pásale `alembic upgrade head`).

## Dónde está cada cosa

- **Añadir o proteger una ruta:** `servicios/gateway/app/rutas.py` (la `TABLA`). Lo que no está en la tabla no sale.
- **Quién puede pasar:** `servicios/gateway/app/autorizador.py` (token) y `cuentas.py` (cuenta activa y rol, recordados 30 segundos).
- **Cómo se encuentra un servicio:** `servicios/gateway/app/registro.py` pregunta a Eureka cada 5 segundos.
- **Cuentas y contraseñas:** `servicios/ms-usuarios/app/`.
- **La apuesta del día y el corte:** `servicios/ms-apuestas/app/recomendaciones.py`; los valores, en `x-corte` de `infra/docker-compose.yml`.
- **Cuándo se elige y se liquida:** `servicios/ms-apuestas/app/tareas.py` y `liquidacion.py`.
- **Qué se descarga y cuándo:** `servicios/ms-carga-datos/app/sincronizacion.py` (los pasos) y `tareas.py` (el horario). Cada fuente tiene su archivo: `football_data.py` y `bsd.py`.
- **Cómo llegan los datos al núcleo:** `servicios/ms-carga-datos/app/entrega.py` los manda y `src/apuestas/ingest/lotes.py` los guarda.
- **Añadir una liga:** en `src/apuestas/core/competitions.py` y en `servicios/ms-carga-datos/app/competiciones.py`. Una prueba avisa si no coinciden.
- **La puerta del núcleo:** `src/apuestas/api/interno.py`. Lo que ofrece a ms-apuestas, en `interno_apuestas.py`; a ms-carga-datos, en `interno_carga.py`.
- **La sesión en el panel:** `web/src/lib/session.ts`, `web/src/lib/api.ts` y `web/src/components/ConSesion.tsx`.
