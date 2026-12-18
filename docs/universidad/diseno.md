# Diseño: Popepo-Bet con 3 microservicios

**Estado:** aprobado el 16-12-2026 con un cambio del dueño: **con Eureka**. **Construido entero el 17-12-2026.** El detalle de cada ruta está en el README de su servicio.

Las decisiones marcadas con **(propuesta)** las tomó la IA; el dueño las vio y no las cambió. Las demás las dio él.

## 1. Para qué

Proyecto del curso de microservicios. Parte del programa Popepo-Bet, que funciona como un solo bloque, y separa **tres** de sus partes en microservicios. El resto sigue junto. Es un proyecto aparte: el programa principal (`Renindstone/Popepo-Bet`) no cambia.

**Qué debe demostrar:** registro y login con JWT, un API gateway que autoriza y enruta, validaciones, una base de datos por servicio, y que un servicio puede caerse sin tumbar a los demás.

### Qué incluye

- Tres microservicios en Python: **Usuarios**, **Carga de datos** y **Apuestas**.
- API gateway con autorizador JWT, rutas por rol y validaciones.
- Eureka: cada servicio se registra al arrancar y el gateway lo encuentra ahí.
- Una base de datos por servicio, cada una en su contenedor.
- Vistas nuevas: registro, login, mi cuenta y administración de usuarios.
- Todo arranca con un solo comando de Docker Compose.

### Qué no incluye

- Convertir todo el programa en microservicios: predicciones, partidos, sorpresas y análisis siguen en el núcleo.
- **(propuesta)** Capturas, explicaciones y mesa de agentes de Claude, Telegram y MCP. Dependen de la suscripción de Claude y de la PC del dueño, y no funcionan dentro de un contenedor. Se borraron de esta rama.
- **(propuesta)** OddsPapi (Betano). Su cupo es de 250 peticiones al mes y lo usa el programa principal.
- **(propuesta)** Kubernetes y colas de mensajes.
- Dinero real: el sistema solo analiza y anota apuestas.

### Qué sería un fracaso

- Que dos servicios lean la misma base de datos: no serían microservicios.
- Que haya que reescribir el modelo estadístico.
- Que se presente el modelo como si le ganara a las casas. No les gana (`docs/es/modelos.md`).

## 2. Vista general

```mermaid
flowchart TB
    P["Panel web (Next.js) :8090"] -->|"/api/** con Bearer JWT"| G["API Gateway :8080<br/>autorizador JWT · rutas · roles"]
    G -->|/api/usuarios| U["ms-usuarios :8081"]
    G -->|"/api/carga (solo ADMIN)"| C["ms-carga-datos :8082"]
    G -->|/api/apuestas| A["ms-apuestas :8083"]
    G -->|/api/futbol| N["Núcleo :8084<br/>partidos · modelo · sorpresas"]
    U --> DU[("usuarios_db")]
    C --> DC[("carga_db")]
    A --> DA[("apuestas_db")]
    N --> DN[("nucleo_db")]
    F["football-data · BSD"] --> C
    E["Eureka :8761<br/>registro de servicios"]
    G -.->|"¿dónde está?"| E
    U & C & A & N -.->|"me registro"| E
    C -->|"lotes de datos (/interno)"| N
    A -->|"candidatas y resultados (/interno)"| N
    A -->|"banca (/interno)"| U
```

Solo el panel (8090), el gateway (8080) y la página de Eureka (8761) se abren a la PC. El resto vive en la red de Docker. Los puertos no chocan con los del programa principal (3000, 8000 y 5433), así que pueden correr los dos a la vez.

| Pieza | Cuenta como microservicio | Tecnología | Base de datos |
|---|---|---|---|
| ms-usuarios | Sí | Python, FastAPI | `usuarios_db` |
| ms-carga-datos | Sí | Python, FastAPI, APScheduler | `carga_db` |
| ms-apuestas | Sí | Python, FastAPI, APScheduler | `apuestas_db` |
| API gateway | No: es la puerta de entrada | Python, FastAPI, httpx | No tiene |
| Eureka | No: es el registro de servicios | Java, Spring Cloud | No tiene |
| Núcleo | No: es el programa que ya existía | Python, FastAPI | `nucleo_db` |
| Panel | No: es el cliente | Next.js | No tiene |

## 3. Opciones que se compararon

### Cómo separar la carga de datos

El núcleo lee partidos, alineaciones y cuotas con SQL en casi todo el código. Es la decisión más difícil.

| Opción | A favor | En contra |
|---|---|---|
| **A. Carga descarga y entrega lotes al núcleo (elegida)** | Cada uno tiene su base. El modelo no se toca. Si el núcleo se cae, los lotes esperan | El núcleo necesita rutas internas para recibirlos |
| B. Carga es dueña de todos los datos de fútbol | Muy pura | Habría que reescribir el análisis y el modelo para pedir todo por HTTP |
| C. Los dos comparten la base | Casi sin trabajo | El curso exige una base por servicio |

### Cómo hacer el gateway

| Opción | A favor | En contra |
|---|---|---|
| **A. Propio, con FastAPI (elegida)** | El autorizador JWT queda en código corto, que se puede explicar y probar | Hay que escribir el reenvío de peticiones |
| B. Kong o Traefik | Producto hecho | La seguridad queda en configuración, más difícil de mostrar en clase |

### Cómo tener Eureka

| Opción | A favor | En contra |
|---|---|---|
| **A. Reutilizar el `discovery-server` de la entrega anterior (elegida)** | Ya está hecho y probado. Es la pieza original de Spring Cloud | Es lo único en Java; se compila dentro de Docker, no hace falta instalar Java |
| B. Un registro propio en Python | Un solo lenguaje | No sería Eureka |

## 4. Eureka y API gateway

### Eureka

- Cada servicio en Python se registra con la librería `py-eureka-client`: avisa cada 5 segundos y se da por caído a los 10.
- El gateway pide a Eureka la dirección del servicio. Si hay varias copias, reparte las peticiones por turnos.
- Si Eureka se cae, el gateway sigue con las últimas direcciones que conoció.
- Los servicios se llaman entre sí también por Eureka, sin pasar por el gateway.

### Gateway

Sigue las mismas reglas que el gateway de `universidad/microservicios`:

1. Las rutas con `/interno` responden 403, también escritas con mayúsculas o codificadas.
2. Borra las cabeceras `X-Usuario-Id`, `X-Usuario-Rol` y `X-Clave-Interna` que mande el cliente.
3. Las rutas públicas pasan sin token. Las demás exigen `Authorization: Bearer <token>` bien firmado y vigente.
4. Comprueba el rol de la ruta.
5. Busca el servicio en Eureka y reenvía la petición con `X-Usuario-Id`, `X-Usuario-Rol` y `X-Clave-Interna`.

| Ruta | Destino | Quién |
|---|---|---|
| `POST /api/usuarios/auth/registro`, `POST /api/usuarios/auth/login` | Usuarios | Público |
| `/api/usuarios/me/**` | Usuarios | Con sesión |
| `GET /api/usuarios`, `PATCH /api/usuarios/{id}` | Usuarios | ADMIN |
| `/api/carga/**` | Carga de datos | ADMIN |
| `/api/apuestas/**` | Apuestas | Con sesión |
| `GET /api/futbol/teams/{id}/logo` | Núcleo | Público: una imagen no puede mandar el token |
| `POST /api/futbol/absences` | Núcleo | ADMIN: cambia el análisis de todos |
| `GET /api/futbol/status` | Núcleo | ADMIN: cuántos datos hay y de cuándo es el modelo |
| Resto de `/api/futbol/**` | Núcleo | Con sesión |
| `GET /api/estado` | El propio gateway | Público: cuántas copias de cada servicio hay en Eureka |

Lo que no está en la tabla responde 404. El núcleo conserva sus rutas en inglés, como en el programa principal. Si un servicio no responde, el gateway devuelve 503 con su nombre.

**JWT:** HS256, firmado por ms-usuarios con `JWT_SECRET` (32 caracteres o más) y válido 8 horas. Lleva `sub` (id), `usuario`, `rol`, `iat` y `exp`.

**Desactivar una cuenta o cambiar su rol tiene efecto en menos de 30 segundos (propuesta).** El gateway pregunta a ms-usuarios por el estado de la cuenta y lo recuerda 30 segundos. Si ms-usuarios está caído, se fía del token, para que las sesiones abiertas sigan funcionando.

**`X-Clave-Interna` (propuesta):** cada servicio rechaza con 403 lo que llegue sin ella. Así nadie puede hacerse pasar por otro usuario aunque un puerto quede abierto por error. En esta rama el núcleo **deja de aceptar peticiones locales sin clave** (`is_local` en `api/app.py`): solo entra lo que trae esta cabecera.

**Errores**, iguales en todos los servicios: `{"error": "CODIGO", "detalle": "mensaje en español"}`.

| Código | Cuándo |
|---|---|
| 400 | Un dato no es válido |
| 401 | Falta el token, venció o es falso; o el login falló |
| 403 | No tiene permiso o la cuenta está desactivada |
| 404 | No existe |
| 409 | Duplicado, o ya hay una sincronización en marcha |
| 429 | Demasiados intentos de login |
| 503 | Un servicio no responde |

## 5. ms-usuarios

Único que conoce contraseñas. Guarda solo su hash (bcrypt).

**Tabla `usuario`:** id, nombre_usuario, correo, clave_hash, rol (`ADMIN` o `APOSTADOR`), activo, banca, moneda, intentos_fallidos, bloqueado_hasta, creado_en, ultimo_acceso.

| Ruta | Qué hace |
|---|---|
| `POST /auth/registro` | Crea la cuenta. Siempre como APOSTADOR, aunque el JSON pida otro rol |
| `POST /auth/login` | Devuelve el JWT |
| `GET /me` · `PUT /me` | Ver y cambiar el perfil (correo) |
| `PUT /me/clave` | Cambiar la contraseña; pide la actual |
| `PUT /me/banca` | Cambiar la banca |
| `GET /?buscar=&pagina=` | Lista de cuentas (ADMIN) |
| `PATCH /{id}` | Activar, desactivar o cambiar el rol (ADMIN) |
| `GET /interno/usuarios/{id}` | Estado, rol y banca, para el gateway y Apuestas |

**Validaciones y reglas**

| Regla | Detalle |
|---|---|
| Nombre de usuario | 3 a 30 letras, números, punto o guion; único sin distinguir mayúsculas |
| Correo | Formato válido, hasta 100 caracteres, en minúsculas y único |
| Contraseña | 8 caracteres o más y 72 bytes como mucho (límite de bcrypt); se escribe dos veces |
| Banca | 0 o más, con dos decimales |
| Login fallido | Mismo mensaje si falla el usuario o la contraseña |
| 5 fallos seguidos | La cuenta espera 15 minutos |
| ADMIN | No puede desactivarse ni quitarse el rol a sí mismo: siempre queda uno |
| Primer ADMIN | Se crea al arrancar con `ADMIN_CLAVE` del `.env`. Sin ella no se crea y se avisa en el registro |

## 6. ms-carga-datos

Descarga de football-data y BSD, guarda lo que bajó y se lo entrega al núcleo. Se llevó `ingest/football_data.py`, `ingest/bsd.py` y las tareas de descarga de `jobs/scheduler.py`. En el núcleo se quedan `ingest/store.py` y `ingest/dedupe.py`, que reconocen equipos y guardan partidos, e `ingest/http.py`, solo para los escudos.

**Tablas**

- `ejecucion`: fuente, tarea, inicio, fin, estado, filas, peticiones y error.
- `lote`: id, tipo, contenido (JSON), estado (`pendiente`, `entregado` o `error`), intentos, error, creado_en, entregado_en.
- `tarea`: nombre y última vez que terminó bien.
- `sincronizacion`: origen, inicio, fin, paso, hechos, total y error. Así el avance se ve igual aunque el servicio se reinicie.

**Entrega.** Cada descarga se guarda primero como lote y después se envía. Si el núcleo no responde, el lote queda pendiente y se reintenta. El núcleo apunta el id de cada lote recibido: si llega dos veces, no lo guarda dos veces. Los lotes entregados se borran a los 7 días.

| Ruta | Qué hace |
|---|---|
| `GET /estado` | Última ejecución de cada fuente y lotes pendientes |
| `GET /ejecuciones?pagina=` | Historial de descargas |
| `POST /sincronizaciones` | Empieza una; 409 si ya hay otra en marcha |
| `GET /sincronizaciones/actual` | Avance |

**Al núcleo le pide y le manda**

| Ruta del núcleo | Qué hace |
|---|---|
| `GET /interno/carga/pendientes` | Qué partidos necesitan alineación, resultado o detalle |
| `POST /interno/carga/lotes` | Recibe un lote: `calendario`, `resultados`, `cuotas` o `detalle` |
| `POST /interno/carga/entrenamiento` | Reentrena el modelo al terminar la carga diaria |

Como no comparte código con el núcleo, se lleva su propia copia de lo que esos módulos necesitan: los identificadores de cada liga en las fuentes y las clases en que se guarda lo descargado. Los nombres de equipos los sigue resolviendo el núcleo. Los escudos también los descarga el núcleo: son imágenes sueltas, no datos.

Reglas que se mantienen: una fuente que falla no detiene a las demás, no se esquivan protecciones anti-bots y hay ritmo entre peticiones.

**Cupo de BSD:** son 7.500 peticiones al día por clave, compartidas con el programa principal si se usa la misma. Por eso el historial viene de una copia (sección 9) y aquí solo se descarga lo del día. Sin clave funciona solo con football-data.

## 7. ms-apuestas

Elige la apuesta del día, guarda las apuestas de cada usuario, anota su resultado y calcula su rendimiento. Se lleva la elección y los contadores de `services/picks.py`, lo de apuestas y banca de `services/tracker.py`, y las cuentas de ganancia de `betting/settlement.py` (`profit`, `combo_profit` y `needs_line`).

En el núcleo se queda `settle`, que decide si una apuesta ganó: necesita goles, córners y jugadores, que son datos suyos. También se quedan `betting/odds.py`, que usa el modelo, y la previa de cada partido (`services/predictions.py`), que se guarda al pedir las candidatas.

**Tablas** (salen de las actuales `pick`, `user_bet` y `user_bet_leg`)

- `recomendacion`: lo que el sistema propuso, con cuota, probabilidad, valor, confianza y resultado.
- `apuesta`: usuario_id, casa, mercado, selección, línea, cuota, importe, resultado y ganancia.
- `seleccion`: cada parte de una combinada.

`usuario_id` y `partido_id` son números que pertenecen a otros servicios, sin clave foránea. Se guarda también una copia del nombre de los equipos, la liga y la fecha, para enseñar el historial aunque el núcleo esté caído.

| Ruta | Qué hace |
|---|---|
| `GET /del-dia?dia=` | Apuesta del día y apuestas con valor |
| `GET /historial` · `GET /contador` | Recomendaciones pasadas y aciertos |
| `GET /corte?dias=` | Todas las que pasaron el corte, no solo la apuesta del día |
| `GET /recomendaciones/{id}/fallo` | Qué se salió de lo esperado en una apuesta del día perdida |
| `GET /mias` · `POST /mias` | Apuestas del usuario; registrar una |
| `POST /mias/combinadas` | Registrar una combinada |
| `GET /rendimiento?dias=` | Ganancia, acierto y banca actual del usuario |

El usuario sale siempre de `X-Usuario-Id`, nunca del JSON: nadie puede ver ni registrar apuestas de otro.

**Validaciones:** cuota mayor que 1, importe mayor que 0, línea obligatoria donde el mercado la necesita, partido existente, y de 2 a 20 selecciones en una combinada.

**Al núcleo le pide**

| Ruta del núcleo | Qué devuelve |
|---|---|
| `GET /interno/candidatas?dia=` | Cuotas del día ya evaluadas: probabilidad, valor y confianza |
| `POST /interno/evaluaciones` | Evalúa lo que el usuario quiere registrar |
| `POST /interno/evaluaciones/combinada` | Lo mismo, para una combinada |
| `POST /interno/liquidaciones` | Resultado y cuota de cierre de una lista de apuestas |
| `GET /interno/recomendacion-fallida` | La previa de un partido frente a lo que pasó |

Apuestas aplica el corte (probabilidad, valor, confianza y rango de cuotas) y elige. El cálculo sigue en el modelo.

**Tareas:** elige a las 09:00, vuelve a mirar cada 10 minutos cuando hay un partido cerca y liquida cada 30 minutos.

**Partidos fusionados:** el núcleo a veces une dos partidos repetidos y uno de los dos ids desaparece. El núcleo guardará el cambio (`partido_fusionado`: id viejo, id nuevo) y `liquidaciones` aceptará el viejo. Sin esto, una apuesta quedaría sin liquidar para siempre.

## 8. Vistas del panel

El menú se adapta: **Datos** y **Usuarios** solo los ve el ADMIN. Sin sesión, todo lleva al login.

```
┌ Entrar ───────────────────┐   ┌ Crear cuenta ─────────────┐
│ Usuario     [___________] │   │ Usuario     [___________] │
│ Contraseña  [___________] │   │ Correo      [___________] │
│ [ Entrar ]                │   │ Contraseña  [___________] │
│ ¿No tienes cuenta? Créala │   │ Repítela    [___________] │
└───────────────────────────┘   │ [ Crear cuenta ]          │
                                └───────────────────────────┘
┌ Mi cuenta ────────────────────────────────────────────────┐
│ renzo · Apostador · desde el 16-12-2026                    │
│ Correo  [renzo@correo.pe]  [Guardar]                       │
│ Banca   [500,00] PEN       [Guardar]                       │
│ Contraseña  [Cambiar]                    [Cerrar sesión]   │
└────────────────────────────────────────────────────────────┘
┌ Usuarios (solo ADMIN) ────────────────────────────────────┐
│ Buscar [________]                                          │
│ Usuario   Correo          Rol           Estado     Acción  │
│ admin     admin@…         ADMIN         Activa     (tú)    │
│ ana       ana@…           [APOSTADOR▾]  Activa     Desactivar │
│ luis      luis@…          [APOSTADOR▾]  Inactiva   Activar │
└────────────────────────────────────────────────────────────┘
```

Los errores de validación salen junto a su campo. El token se guarda en `sessionStorage`: se borra al cerrar la pestaña. **(propuesta)**

## 9. Datos iniciales

- **Núcleo:** se carga con una copia de la base del programa principal, sin las tablas de usuarios, apuestas ni capturas. La copia no se sube al repositorio. Sin ella, la primera carga baja sola 4 temporadas: con clave de BSD, en una media hora.
- **Usuarios y Apuestas:** empiezan vacías, salvo el ADMIN.

## 10. Qué pasa si algo se cae

| Se cae | Sigue funcionando | No funciona |
|---|---|---|
| Usuarios | Quien ya entró sigue usando el resto | Registro, login y perfil |
| Carga de datos | Todo, con los últimos datos | Sincronizar y ver el estado de las fuentes |
| Apuestas | Partidos, análisis y sorpresas | Apuesta del día y mis apuestas |
| Núcleo | Login, perfil, historial de mis apuestas y las descargas, que esperan como lotes | Partidos, análisis y registrar apuestas |
| Eureka | Todo, con las últimas direcciones conocidas | Encontrar un servicio que arranque después |

Es la demostración principal para la clase: apagar un contenedor y ver que el resto responde.

## 11. Orden de trabajo

Cada etapa termina con algo que se puede enseñar.

| Etapa | Resultado |
|---|---|
| 0. Contenedores | Eureka, el núcleo, su base y el panel arrancan con Docker Compose |
| 1. Usuarios y gateway | Registro, login, mi cuenta y administración; todo pasa por el gateway con JWT |
| 2. Apuestas | Apuesta del día y mis apuestas salen del servicio nuevo, con su base |
| 3. Carga de datos | Las descargas salen del núcleo y llegan por lotes |
| 4. Cierre | Prueba completa, capturas y guion de la demostración |

**Pruebas:** cada servicio tiene las suyas con pytest, además de una prueba que levanta todo y recorre registro, login, apuesta, permisos del ADMIN y caída de un servicio.

## 12. Estructura

```
servicios/
  discovery-server/ Eureka, traído de la entrega anterior
  gateway/          autorizador JWT y rutas
  ms-usuarios/
  ms-carga-datos/
  ms-apuestas/
src/apuestas/       el núcleo
web/                el panel
infra/              docker-compose.yml (todo), cargar-nucleo.sh (poner una copia) y probar.sh (prueba completa)
docs/universidad/   este diseño y el estado
```

Cada servicio tiene su `Dockerfile`, su `README.md` con el contrato y sus pruebas. No importan código de otro servicio ni del núcleo.

## 13. Lo que decide quien programe

Nombres internos, librerías menores, índices y formato exacto de los JSON, siempre que el contrato quede en el `README.md` del servicio.
