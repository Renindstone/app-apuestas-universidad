# API Gateway · puerto 8080

La única puerta del sistema. No tiene base de datos ni reglas de negocio: autoriza, busca el servicio en Eureka y reenvía.

## Qué hace con cada petición

1. **Ruta** (`rutas.py`). La decodifica del todo y la busca en la tabla. Lo que no está responde 404, y todo lo que lleve `interno`, 403.
2. **Autorizador** (`autorizador.py`). Si la ruta no es pública, exige `Authorization: Bearer <token>`: firma HS256, fecha y que traiga usuario y rol.
3. **Cuenta** (`cuentas.py`). Pregunta a ms-usuarios si sigue activa y qué rol tiene, y lo recuerda 30 segundos. Si ms-usuarios no responde, vale lo último que supo o, si no, el token, y no vuelve a preguntar en 10 segundos para no hacer esperar.
4. **Permiso**. Las rutas de administración exigen el rol ADMIN.
5. **Reenvío** (`main.py` y `registro.py`). Elige una copia por turnos y le manda `X-Usuario-Id`, `X-Usuario-Rol` y `X-Clave-Interna`. Las que mande el cliente con esos nombres se pierden.

Si un servicio no conecta, un GET prueba con otra copia. Lo demás no se repite, para no registrar algo dos veces.

## Rutas

| Ruta | Servicio | Quién |
|---|---|---|
| `POST /api/usuarios/auth/registro`, `POST /api/usuarios/auth/login` | MS-USUARIOS | Público |
| `GET, PUT /api/usuarios/me`, `PUT /api/usuarios/me/clave`, `PUT /api/usuarios/me/banca` | MS-USUARIOS | Con sesión |
| `GET /api/usuarios`, `PATCH /api/usuarios/{id}` | MS-USUARIOS | ADMIN |
| `GET /api/apuestas/del-dia`, `historial`, `contador`, `corte`, `rendimiento` y `recomendaciones/{id}/fallo` | MS-APUESTAS | Con sesión |
| `GET, POST /api/apuestas/mias`, `POST /api/apuestas/mias/combinadas` | MS-APUESTAS | Con sesión |
| `GET /api/futbol/teams/{id}/logo` | NUCLEO | Público |
| `GET /api/carga/estado`, `ejecuciones` y `sincronizaciones/actual`, `POST /api/carga/sincronizaciones` | MS-CARGA-DATOS | ADMIN |
| `POST /api/futbol/absences`, `GET /api/futbol/status` | NUCLEO | ADMIN |
| Partidos, análisis, evaluar cuota y sorpresas en `/api/futbol/...` | NUCLEO | Con sesión |
| `GET /api/estado` | El gateway | Público: copias encendidas de cada servicio |

Añadir una ruta es añadir una línea a `TABLA`, en `app/rutas.py`.

## Errores propios

`{"error": "CODIGO", "detalle": "mensaje"}`

| HTTP | Código | Cuándo |
|---|---|---|
| 401 | `NO_AUTORIZADO` | Sin token, vencido, mal firmado, o la cuenta ya no existe |
| 403 | `SIN_PERMISO`, `CUENTA_DESACTIVADA`, `RUTA_INTERNA` | |
| 404 | `RUTA_NO_ENCONTRADA` | No está en la tabla |
| 503 | `SERVICIO_NO_DISPONIBLE` | El servicio no responde; dice cuál |

## Pruebas

```bash
cd servicios/gateway && pip install -r requirements.txt pytest && pytest
```

No necesitan nada encendido: los servicios son de mentira.
