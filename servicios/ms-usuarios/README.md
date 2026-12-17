# ms-usuarios · puerto 8081 · base `usuarios_db`

Cuentas, contraseñas, sesiones y permisos. Es el único servicio que conoce las contraseñas, y solo guarda su hash (bcrypt).

Solo atiende a quien manda `X-Clave-Interna`: el gateway y los otros servicios. El usuario llega en `X-Usuario-Id` y su rol en `X-Usuario-Rol`. Se registra en Eureka como `MS-USUARIOS`.

## Contrato

Por el gateway, cada ruta lleva delante `/api/usuarios`.

| Ruta | Quién | Recibe | Responde |
|---|---|---|---|
| `POST /auth/registro` | Público | `nombre_usuario`, `correo`, `clave`, `clave_repetida` | 201 `{id, nombre_usuario, rol}`. Siempre APOSTADOR |
| `POST /auth/login` | Público | `nombre_usuario`, `clave` | `{token, expira_en, usuario: {id, nombre_usuario, rol}}` |
| `GET /me` | Con sesión | | Perfil: lo anterior más `correo`, `activo`, `banca`, `moneda`, `creado_en`, `ultimo_acceso` |
| `PUT /me` | Con sesión | `correo` | Perfil |
| `PUT /me/clave` | Con sesión | `clave_actual`, `clave`, `clave_repetida` | Perfil |
| `PUT /me/banca` | Con sesión | `banca`, `moneda` (PEN, USD o EUR) | Perfil |
| `GET /?buscar=&pagina=` | ADMIN | | `{total, pagina, por_pagina, usuarios: [perfil]}` |
| `PATCH /{id}` | ADMIN | `activo` y/o `rol` | Perfil |
| `GET /interno/usuarios/{id}` | Otros servicios | | `{id, nombre_usuario, rol, activo, banca, moneda}` |

## El token

JWT firmado con HS256 y `JWT_SECRET`, válido 8 horas. Lleva `sub` (id), `usuario`, `rol`, `iat` y `exp`. Este servicio lo firma; el gateway lo valida.

## Reglas

| Regla | Detalle |
|---|---|
| Nombre de usuario | De 3 a 30 letras sin tilde, números, puntos o guiones. Único: «Ana» y «ana» son la misma cuenta. «admin» está reservado |
| Correo | Válido, hasta 100 caracteres, en minúsculas y único |
| Contraseña | 8 caracteres o más y 72 bytes como mucho: bcrypt no mira más allá |
| Banca | 0 o más, con dos decimales |
| Login fallido | El mismo mensaje si falla el usuario o la contraseña |
| 5 fallos seguidos | La cuenta espera 15 minutos |
| Administradores | Nadie se quita el acceso a sí mismo y siempre queda uno activo |
| Primer ADMIN | Se crea al arrancar con `ADMIN_CLAVE`. Cambiarla después no cambia su contraseña |

Los únicos los garantiza la base de datos con un índice: si llegan dos registros iguales a la vez, uno da 201 y el otro 409.

## Errores

`{"error": "CODIGO", "detalle": "mensaje", "campo": "correo"}`. `campo` solo sale cuando el error es de un dato.

| HTTP | Códigos |
|---|---|
| 400 | `DATO_INVALIDO` |
| 401 | `CREDENCIALES_INVALIDAS`, `NO_AUTORIZADO` |
| 403 | `NO_INTERNO`, `SIN_PERMISO`, `CUENTA_DESACTIVADA` |
| 404 | `NO_ENCONTRADO` |
| 409 | `USUARIO_DUPLICADO`, `ADMIN_PROTEGIDO` |
| 429 | `DEMASIADOS_INTENTOS` |
| 500 | `ERROR_INTERNO` |

## El código

`main.py` (rutas) → `usuarios.py` (reglas) → `modelos.py` (tabla). Aparte: `seguridad.py` (bcrypt y JWT), `errores.py`, `eureka.py` y `config.py`.

## Pruebas

Necesitan PostgreSQL, porque los únicos y la concurrencia dependen de él:

```bash
docker run -d --name pruebas-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=pruebas postgres:19
cd servicios/ms-usuarios && pip install -r requirements.txt pytest httpx && pytest
```
