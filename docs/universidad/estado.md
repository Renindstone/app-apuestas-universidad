# Estado del proyecto universitario

Última actualización: 16-12-2026. Actualízalo al terminar cada cambio.

## Dónde estamos

**Diseño aprobado con Eureka** ([diseno.md](diseno.md)) y **plan de las etapas 0 y 1 escrito, a la espera de su visto bueno** ([plan-1-usuarios-y-gateway.md](plan-1-usuarios-y-gateway.md)). La rama contiene el programa principal tal como estaba en `Popepo-Bet` v0.11.0 (commit `e9d9cb7`) y estos documentos. **Aún no existe ningún microservicio, ni `servicios/` ni `infra/`.**

| Etapa | Estado |
|---|---|
| Diseño | Aprobado |
| 0. Contenedores | Planificada |
| 1. Usuarios y gateway | Planificada |
| 2. Apuestas | Sin plan todavía |
| 3. Carga de datos | Sin plan todavía |
| 4. Cierre | Sin empezar |

## Decisiones del dueño

| Fecha | Decisión |
|---|---|
| 16-12-2026 | Solo 3 microservicios: Usuarios, Carga de datos y Apuestas. El resto del programa sigue junto |
| 16-12-2026 | En Python: el curso no exige lenguaje |
| 16-12-2026 | Una base de datos por servicio: lo exige el curso |
| 16-12-2026 | Con autorizador JWT, API gateway, rutas y validaciones |
| 16-12-2026 | Vistas: registro, login, perfil y una página donde el ADMIN ve las cuentas, las activa o desactiva y cambia su rol |
| 16-12-2026 | Vive en `app-apuestas-universidad`, en una rama nueva. Es un proyecto aparte del principal |
| 16-12-2026 | Con Eureka; el resto de lo propuesto se queda como estaba |

## La PC del dueño

- Docker Desktop 4.103.0 **con el motor Docker VMM**: WSL está deshabilitado y no hace falta. Comprobado el 16-12-2026: descarga imágenes, abre puertos y sale a internet.
- Está en `%LOCALAPPDATA%\Programs\DockerDesktop`. Si una terminal no encuentra `docker-credential-desktop`, falta en el PATH su carpeta `resources\bin`.
- Su máquina virtual viene con 2 GB de memoria. Hay que subirla a 6 GB (tarea 1 del plan).

## Siguiente paso

1. El dueño da el visto bueno al plan 1.
2. Ejecutarlo tarea por tarea.
3. Escribir el plan de la etapa 2 (Apuestas).
