# Plan 1: contenedores, Eureka, Usuarios y gateway

> **Terminado el 17-12-2026. Es historial: no lo ejecutes.** Cómo está hoy cada cosa lo dicen [estado.md](estado.md) y el README de cada servicio.

**Objetivo:** que cualquiera pueda crear una cuenta, entrar y usar el programa actual a través de un gateway con JWT, todo con un comando de Docker.

**Arquitectura:** el programa actual pasa a ser el núcleo, dentro de un contenedor. Delante va un gateway en FastAPI que valida el JWT y encuentra los servicios en Eureka. ms-usuarios es el primer microservicio, con su propia base.

**Tecnologías:** Python 3.14, FastAPI, SQLAlchemy, PyJWT, bcrypt, httpx, py-eureka-client, PostgreSQL 19, Spring Cloud Eureka, Next.js 16, Docker Compose.

**Diseño:** [diseno.md](diseno.md). Cubre las etapas 0 y 1. Apuestas es el [plan 2](plan-2-apuestas.md) y Carga de datos, el [plan 3](plan-3-carga-de-datos.md).

## Reglas para todas las tareas

- Código, comentarios, mensajes y commits en español.
- Puertos: panel 8090, gateway 8080, Eureka 8761, ms-usuarios 8081, núcleo 8084. Solo los tres primeros se publican, y en `127.0.0.1`. No usar 3000, 8000 ni 5433: son del programa principal, que sigue corriendo.
- Errores: `{"error": "CODIGO", "detalle": "mensaje en español"}`.
- JWT: HS256, `JWT_SECRET` de 32 caracteres o más, 8 horas, con `sub`, `usuario`, `rol`, `iat` y `exp`.
- Cabeceras internas: `X-Usuario-Id`, `X-Usuario-Rol` y `X-Clave-Interna`.
- Roles: `ADMIN` y `APOSTADOR`.
- Los servicios no importan código de otro servicio ni del núcleo.
- Nunca se sube `.env` ni una copia de base de datos.
- Commit y push a `origin universidad/tres-microservicios` al final de cada tarea.

## A qué prestar atención

Casos que el diseño no nombra y que pueden fallarle a una persona. Cada uno tiene su prueba.

1. Doble clic en «Crear cuenta»: dos registros a la vez dan un 201 y un 409, nunca un 500 (tarea 3).
2. Contraseña con tildes o ñ: el límite es de 72 **bytes**, no de 72 letras (tarea 3).
3. Ruta interna disfrazada (`/%69nterno`, `/Interno`, codificada dos veces, `..`): nunca llega al servicio (tarea 5).
4. Cuenta desactivada con la sesión abierta: deja de entrar en menos de 30 segundos (tarea 6).
5. Sesión vencida en mitad del uso: el panel vuelve al login y, al entrar, regresa a la misma página (tarea 7).

## Archivos

```
Dockerfile                      núcleo (API y worker)
web/Dockerfile                  panel
infra/docker-compose.yml        todo el sistema
infra/cargar-nucleo.sh          copia los datos del programa principal al núcleo
infra/probar.sh                 prueba completa con todo encendido
servicios/discovery-server/     Eureka, traído de universidad/microservicios
servicios/ms-usuarios/
  app/config.py  app/modelos.py  app/errores.py  app/seguridad.py  app/usuarios.py  app/main.py
  tests/  Dockerfile  requirements.txt  README.md
servicios/gateway/
  app/config.py  app/rutas.py  app/autorizador.py  app/registro.py  app/main.py
  tests/  Dockerfile  requirements.txt  README.md
src/apuestas/api/interno.py     clave interna y registro en Eureka del núcleo
web/src/lib/session.ts          token y sesión en el navegador
web/src/components/cuenta/      Entrar, CrearCuenta, MiCuenta, Usuarios
web/src/app/{entrar,crear-cuenta,cuenta,usuarios}/page.tsx
```

---

### Tarea 1: el programa actual en contenedores, con Eureka

**Archivos:** crear `Dockerfile`, `.dockerignore`, `web/Dockerfile`, `web/.dockerignore`, `infra/docker-compose.yml`, `infra/cargar-nucleo.sh` y `servicios/discovery-server/**`; modificar `.env.example`.

**Deja listo:** servicios de Compose `eureka`, `nucleo-db`, `nucleo`, `nucleo-worker` y `panel`, en la red `apuestas-uni` y con el proyecto `apuestas-universidad`.

- [x] **Subir la memoria de Docker a 6 GB.** Guardar una copia de `settings-store.json`, añadir `"MemoryMiB": 6144` con Docker detenido y arrancarlo. Comprobar: `docker info --format '{{.MemTotal}}'` da más de 6.000.000.000. Si este motor no lee ese ajuste, pedir al dueño que lo cambie en Settings → Resources.
- [x] **Traer Eureka:** copiar `servicios/renzo/discovery-server` de la rama `origin/universidad/microservicios` a `servicios/discovery-server`, sin cambios en su código.
- [x] **Dockerfile del núcleo:** base `python:3.14-slim`, instala el paquete, usuario sin privilegios. La API arranca con `alembic upgrade head` y `apuestas api --host 0.0.0.0 --port 8084`; el worker usa la misma imagen con `apuestas worker`. Los dos comparten el volumen `nucleo-var` en `/app/var`.
- [x] **Dockerfile del panel:** compila con `NEXT_PUBLIC_API_URL=http://localhost:8080/api/futbol` y arranca en el 8090.
- [x] **Compose:** `nucleo-db` es `postgres:19` con volumen propio y `healthcheck`; `nucleo` espera a que esté sana. Cada contraseña sale de `.env` y, si falta, Compose se detiene con un mensaje que la nombra.
- [x] **`.env.example`:** `JWT_SECRET`, `CLAVE_INTERNA`, `ADMIN_CLAVE`, `NUCLEO_DB_CLAVE`, `USUARIOS_DB_CLAVE` y `APUESTAS_BSD_KEY`, sin valores y con una línea que explique cada una.
- [x] **`infra/cargar-nucleo.sh <copia.dump>`:** restaura en `nucleo-db` una copia hecha con `pg_dump -Fc`, sin las filas de `app_user`, `user_bet`, `user_bet_leg`, `odds_capture`, `pick_review`, `review_vote` y `ai_note`, y después reentrena. La copia se hace desde el programa principal, que no se detiene.
- [x] **Comprobar:** `docker compose -f infra/docker-compose.yml --env-file .env up -d --build`; `docker compose ps` muestra todo sano; http://localhost:8761 abre la página de Eureka; el núcleo tiene más de 30.000 partidos.
- [x] **Commit:** «El programa actual en contenedores, con Eureka».

### Tarea 2: el núcleo solo atiende al gateway

**Archivos:** crear `src/apuestas/api/interno.py`; modificar `src/apuestas/api/app.py`, `src/apuestas/config.py`, `src/apuestas/services/tracker.py`, `src/apuestas/jobs/scheduler.py` y `pyproject.toml`; reescribir `tests/test_api_auth.py`.

**Deja listo:** `current_user(x_clave_interna, x_usuario_id) -> str`, que devuelve `"u<id>"`: es el `username` del núcleo hasta que las apuestas salgan en la etapa 2. Ajustes `APUESTAS_CLAVE_INTERNA` y `APUESTAS_EUREKA_URL`.

- [x] **Pruebas que fallan:**

```python
def test_sin_clave_interna_no_entra_ni_desde_la_propia_maquina(cliente):
    assert cliente.get("/matches").status_code == 403

def test_el_usuario_sale_de_la_cabecera(cliente, interna):
    assert cliente.get("/me", headers=interna | {"X-Usuario-Id": "7"}).json()["username"] == "u7"

def test_con_clave_pero_sin_usuario_responde_401(cliente, interna):
    assert cliente.get("/bets", headers=interna).status_code == 401

def test_health_y_escudos_no_piden_usuario(cliente, interna):
    assert cliente.get("/health").status_code == 200
    assert cliente.get("/teams/999999/logo", headers=interna).status_code == 404

def test_la_ia_esta_apagada_para_todos(s):
    assert tracker.ai_enabled(s, "u7") is False
```

- [x] **Implementar.** La clave se compara con `hmac.compare_digest`. Se quitan `is_local`, `X-API-Key` y CORS: ya los atiende el gateway. `ai_enabled` devuelve siempre `False`, y el worker no programa `ai_notes` ni `verdict`: así el panel esconde solo las capturas y los agentes.
- [x] **Registrar el núcleo en Eureka** como `NUCLEO` en el `lifespan`, con latido de 5 s y caducidad de 10 s. Si Eureka no responde, la API arranca igual y lo reintenta.
- [x] **Comprobar:** `pytest` del núcleo en verde; `NUCLEO` aparece en http://localhost:8761.
- [x] **Commit:** «El núcleo solo atiende al gateway y se registra en Eureka».

### Tarea 3: ms-usuarios, registro y login

**Archivos:** crear `servicios/ms-usuarios/` completo, salvo perfil y administración; añadir `usuarios-db` y `ms-usuarios` al Compose.

**Deja listo:**
- `seguridad.crear_token(usuario: Usuario) -> str`, `seguridad.hash_clave(clave: str) -> str`, `seguridad.clave_correcta(clave: str, hash: str) -> bool`
- `usuarios.registrar(s, datos: RegistroEntrada) -> Usuario`, `usuarios.entrar(s, nombre: str, clave: str, ahora: datetime) -> Usuario`
- `errores.ErrorApi(estado: int, codigo: str, detalle: str)`
- `POST /auth/registro` → 201 `{"id", "nombre_usuario", "rol"}`; `POST /auth/login` → 200 `{"token", "expira_en": 28800, "usuario": {"id", "nombre_usuario", "rol"}}`

- [x] **Pruebas que fallan** (PostgreSQL de prueba; cada una empieza con la tabla vacía):

```python
def test_registro_crea_un_apostador_aunque_pida_otro_rol(api):
    r = api.post("/auth/registro", json=ANA | {"rol": "ADMIN"})
    assert (r.status_code, r.json()["rol"]) == (201, "APOSTADOR")

@pytest.mark.parametrize("cambio, campo", [
    ({"nombre_usuario": "ab"}, "nombre_usuario"), ({"nombre_usuario": "ana maria"}, "nombre_usuario"),
    ({"correo": "ana@"}, "correo"), ({"clave": "1234567"}, "clave"),
    ({"clave": "ñ" * 40}, "clave"),            # 80 bytes
    ({"clave_repetida": "otra-clave"}, "clave_repetida")])
def test_registro_dice_que_campo_esta_mal(api, cambio, campo):
    r = api.post("/auth/registro", json=ANA | cambio)
    assert (r.status_code, r.json()["error"], r.json()["campo"]) == (400, "DATO_INVALIDO", campo)

@pytest.mark.parametrize("otra", [{"nombre_usuario": "ANA"}, {"correo": "ANA@Correo.pe"}])
def test_usuario_y_correo_unicos_sin_mirar_mayusculas(api, otra): ...        # 409 USUARIO_DUPLICADO

def test_dos_registros_a_la_vez_dan_un_201_y_un_409(api): ...               # dos hilos

def test_login_da_un_token_de_8_horas(api):
    datos = jwt.decode(entrar(api)["token"], SECRETO, algorithms=["HS256"])
    assert datos["exp"] - datos["iat"] == 28800 and datos["rol"] == "APOSTADOR" and datos["usuario"] == "ana"

def test_mismo_mensaje_si_falla_el_usuario_o_la_clave(api): ...             # 401 CREDENCIALES_INVALIDAS, cuerpos iguales

def test_cinco_fallos_bloquean_15_minutos_y_entrar_bien_borra_la_cuenta(api, reloj): ...  # 429 DEMASIADOS_INTENTOS

def test_cuenta_desactivada_no_entra(api): ...                              # 403 CUENTA_DESACTIVADA, solo con la clave correcta

def test_sin_clave_interna_responde_403(api_sin_clave): ...                 # NO_INTERNO

def test_el_admin_se_crea_una_sola_vez_con_ADMIN_CLAVE(): ...
```

- [x] **Implementar.** Nombre de usuario: `^[A-Za-z0-9.-]{3,30}$`. Únicos con índices sobre `lower(...)`: el 409 sale de la base de datos, no de mirar antes. Si el usuario no existe se compara igual contra un hash fijo, para que la respuesta tarde lo mismo. Las tablas se crean al arrancar. Se registra en Eureka como `MS-USUARIOS`.
- [x] **Comprobar:** pruebas en verde; `MS-USUARIOS` en Eureka; Swagger en `/docs`.
- [x] **`README.md`** con el contrato, las validaciones y cómo probarlo.
- [x] **Commit:** «Microservicio de usuarios: registro y login con JWT».

### Tarea 4: ms-usuarios, perfil y administración

**Archivos:** modificar `servicios/ms-usuarios/app/usuarios.py`, `app/main.py` y `README.md`; crear `tests/test_perfil.py` y `tests/test_admin.py`.

**Deja listo:** `GET /me`, `PUT /me` `{correo}`, `PUT /me/clave` `{clave_actual, clave, clave_repetida}`, `PUT /me/banca` `{banca, moneda}`, `GET /?buscar=&pagina=` → `{"total", "pagina", "usuarios": [...]}` (20 por página), `PATCH /{id}` `{activo?, rol?}`, `GET /interno/usuarios/{id}` → `{"id", "nombre_usuario", "rol", "activo", "banca", "moneda"}`.

- [x] **Pruebas que fallan:** `test_ninguna_respuesta_trae_el_hash`, `test_cambiar_la_clave_pide_la_actual`, `test_banca_negativa_o_con_tres_decimales_responde_400`, `test_un_apostador_no_ve_la_lista` (403 SIN_PERMISO, también llamando al servicio sin gateway), `test_buscar_por_nombre_o_correo`, `test_el_admin_desactiva_y_cambia_el_rol`, `test_el_admin_no_puede_desactivarse_ni_quitarse_el_rol` (409 ADMIN_PROTEGIDO), `test_cuenta_que_no_existe_responde_404`.
- [x] **Implementar** y dejar las pruebas en verde.
- [x] **Commit:** «Perfil y administración de cuentas».

### Tarea 5: gateway, rutas y autorizador JWT

**Archivos:** crear `servicios/gateway/app/{config,rutas,autorizador}.py` y sus pruebas.

**Deja listo:**
- `rutas.resolver(metodo: str, ruta: str) -> Destino`; `Destino(servicio: str, ruta: str, acceso: Literal["publico", "sesion", "admin"])`
- `autorizador.leer_token(cabecera: str | None) -> Sesion`; `Sesion(usuario_id: int, usuario: str, rol: str)`
- `ErrorGateway(estado: int, codigo: str, detalle: str)`

- [x] **Pruebas que fallan:**

```python
@pytest.mark.parametrize("metodo, ruta, servicio, destino, acceso", [
    ("POST", "/api/usuarios/auth/login", "MS-USUARIOS", "/auth/login", "publico"),
    ("GET", "/api/usuarios/me", "MS-USUARIOS", "/me", "sesion"),
    ("GET", "/api/usuarios", "MS-USUARIOS", "/", "admin"),
    ("PATCH", "/api/usuarios/7", "MS-USUARIOS", "/7", "admin"),
    ("GET", "/api/futbol/matches", "NUCLEO", "/matches", "sesion"),
    ("GET", "/api/futbol/teams/5/logo", "NUCLEO", "/teams/5/logo", "publico"),
    ("POST", "/api/futbol/absences", "NUCLEO", "/absences", "admin"),
    ("POST", "/api/futbol/sync", "NUCLEO", "/sync", "admin"),
    ("GET", "/api/futbol/status", "NUCLEO", "/status", "admin")])
def test_tabla_de_rutas(metodo, ruta, servicio, destino, acceso): ...

@pytest.mark.parametrize("ruta", ["/api/usuarios/interno/usuarios/1", "/api/usuarios/%69nterno/usuarios/1",
    "/api/usuarios/Interno/usuarios/1", "/api/usuarios/%2569nterno/usuarios/1", "/api/futbol/x/../interno/a",
    "/api/futbol/%2e%2e/interno/a", "/api/usuarios//interno/usuarios/1"])
def test_las_rutas_internas_no_salen(ruta): ...                             # ErrorGateway 403 o 404

@pytest.mark.parametrize("ruta", ["/api/futbol/captures", "/api/futbol/me", "/api/futbol/radar/investigate", "/api/otra", "/"])
def test_lo_que_no_esta_en_la_tabla_responde_404(ruta): ...

def test_token_vencido_mal_firmado_sin_rol_o_con_algoritmo_none_responde_401(): ...  # NO_AUTORIZADO
```

- [x] **Implementar.** La ruta se decodifica hasta que no cambie y se rechaza si contiene `..`, `//` o `\`. `jwt.decode` fija `algorithms=["HS256"]` y exige `exp`, `sub` y `rol`. El gateway no arranca si `JWT_SECRET` tiene menos de 32 caracteres.
- [x] **Commit:** «Gateway: tabla de rutas y autorizador JWT».

### Tarea 6: gateway, reenvío con Eureka

**Archivos:** crear `servicios/gateway/app/{registro,main}.py`, sus pruebas, `Dockerfile` y `README.md`; añadir `gateway` al Compose.

**Usa:** lo de la tarea 5 y `GET /interno/usuarios/{id}` de la tarea 4.

**Deja listo:** `registro.direccion(servicio: str) -> str | None` (por turnos entre las copias) y `registro.copias() -> dict[str, int]`; `GET /api/estado` → `[{"servicio", "copias"}]`.

- [x] **Pruebas que fallan** (con servicios de mentira de `httpx.MockTransport`): `test_borra_las_cabeceras_falsas_y_pone_las_del_token`, `test_un_apostador_no_entra_en_rutas_de_admin` (403), `test_cuenta_desactivada_pierde_el_acceso_al_pasar_30_segundos`, `test_el_rol_que_vale_es_el_de_la_cuenta_no_el_del_token`, `test_si_usuarios_no_responde_se_fia_del_token`, `test_servicio_sin_copias_responde_503_con_su_nombre`, `test_reparte_entre_dos_copias`, `test_si_eureka_se_cae_usa_la_ultima_direccion`, `test_conserva_codigo_cuerpo_consulta_e_idioma`, `test_cors_solo_acepta_el_panel`.
- [x] **Implementar.** Espera 2 s para conectar y 30 s para responder (recalcular apuestas tarda). Un GET que no conecta se reintenta con otra copia; un POST no, para no registrar dos veces.
- [x] **Comprobar** con todo encendido: registro y login por el 8080, y `GET /api/futbol/matches` con el token devuelve partidos.
- [x] **Commit:** «Gateway: reenvío por Eureka y estado de los servicios».

### Tarea 7: panel, entrar y crear cuenta

**Archivos:** crear `web/src/lib/session.ts`, `web/src/components/cuenta/{Entrar,CrearCuenta}.tsx`, sus páginas y `web/src/components/ConSesion.tsx`; modificar `web/src/lib/api.ts`, `web/src/lib/me.ts` y `web/src/app/layout.tsx`.

**Deja listo:** `getSession(): Session | null`, `saveSession(s: Session)`, `clearSession()` y `useSession()`; `Session = { token: string; usuario: { id: number; nombre_usuario: string; rol: "ADMIN" | "APOSTADOR" } }`. `api()` admite rutas que empiezan por `/api/` para los servicios que no son el núcleo.

Antes de escribir: leer `web/AGENTS.md` y seguir la skill `disenio-panel`. Los textos, en español e inglés con `tr()`.

- [x] **`api.ts`:** manda `Authorization: Bearer`, lee `detalle` además de `detail` y entrega `campo`. Con un 401 fuera del login, borra la sesión y va a `/entrar?volver=<ruta actual>`. `volver` solo acepta rutas propias: empieza por `/` y no por `//`.
- [x] **`ConSesion`:** sin sesión, cualquier página lleva a `/entrar`, salvo `/entrar` y `/crear-cuenta`.
- [x] **Formularios:** etiqueta visible, `autocomplete` (`username`, `current-password`, `new-password`, `email`), error junto a su campo y anunciado a lectores de pantalla, y botón desactivado mientras se envía. Crear la cuenta inicia sesión.
- [x] **Comprobar:** `npm run lint` y `npm run build`; en el navegador, crear cuenta, entrar, borrar el token a mano en «Partidos» y ver que tras entrar vuelve a «Partidos».
- [x] **Commit:** «Panel: entrar y crear cuenta».

### Tarea 8: panel, mi cuenta y usuarios

**Archivos:** crear `web/src/components/cuenta/{MiCuenta,Usuarios}.tsx` y sus páginas; modificar `web/src/components/Nav.tsx`.

**Usa:** rutas de la tarea 4 por el gateway (`/api/usuarios/...`) y `useSession()`.

- [x] **Mi cuenta:** correo, contraseña y cerrar sesión. La banca se queda en «Mis apuestas» hasta la etapa 2: si no, habría dos.
- [x] **Usuarios (ADMIN):** tabla con búsqueda, páginas, rol y activar o desactivar. Desactivar pide confirmación. La propia fila no tiene acciones. En el celular, cada cuenta es una ficha.
- [x] **Menú:** «Datos» y «Usuarios» solo para ADMIN; «Mi cuenta» para todos. Si un apostador escribe `/usuarios` o `/datos` a mano, ve «No tienes permiso».
- [x] **Comprobar** con las dos cuentas, en escritorio y celular, claro y oscuro.
- [x] **Commit:** «Panel: mi cuenta y administración de usuarios».

### Tarea 9: prueba completa y documentación

**Archivos:** crear `infra/probar.sh`; modificar `README.md`, `AGENTS.md` y `docs/universidad/estado.md`.

- [x] **`infra/probar.sh`** recorre, con todo encendido, y se detiene en el primer fallo: registro → login → `/me` → partidos con token (200) y sin token (401) → `/api/usuarios` como apostador (403) y como ADMIN (200) → desactivar y comprobar el 403 en menos de 35 s → apagar `ms-usuarios` y comprobar que los partidos responden y el login da 503 → volver a encenderlo y esperar a que el login funcione.
- [x] **README:** cómo encenderlo, entrar como ADMIN, apagarlo y qué hacer si algo falla.
- [x] **Estado:** etapas 0 y 1 terminadas, lo aprendido y el paso siguiente.
- [x] **Commit:** «Prueba completa de usuarios y gateway».
