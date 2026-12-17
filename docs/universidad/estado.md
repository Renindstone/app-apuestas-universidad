# Estado del proyecto universitario

Última actualización: 16-12-2026. Actualízalo al terminar cada cambio.

## Dónde estamos

**Funcionan dos de los tres microservicios, Usuarios y Apuestas**, con el gateway, Eureka, el núcleo en contenedores y el panel. Son el [plan 1](plan-1-usuarios-y-gateway.md) y el [plan 2](plan-2-apuestas.md). La descarga de datos sigue dentro del núcleo hasta la etapa 3.

| Etapa | Estado |
|---|---|
| Diseño | Aprobado |
| 0. Contenedores | Terminada |
| 1. Usuarios y gateway | Terminada |
| 2. Apuestas | Terminada |
| 3. Carga de datos | Sin plan todavía |
| 4. Cierre | Sin empezar |

## Qué conviene saber

- **El núcleo ya no sabe de usuarios ni de apuestas.** Se borraron también las capturas, la mesa de agentes, las notas de Claude, Telegram y MCP (decisión del dueño). Siguen en el programa principal y en el historial de git, antes del commit `6f57834`.
- **El historial de aciertos empezó de cero el 16-12-2026.**
- **El corte** está en `x-corte` de `infra/docker-compose.yml`, y lo leen el núcleo y ms-apuestas.
- **Si un servicio está apagado**, la primera petición espera 2 a 4 segundos y las siguientes no: se deja de preguntar durante 10.
- **Las tablas de ms-usuarios y ms-apuestas se crean solas, pero no cambian solas:** si una tabla con datos necesita una columna nueva, hará falta Alembic.
- **Copia de antes de quitar las apuestas del núcleo:** `var/backups/nucleo-antes-sin-apuestas.dump`, solo en la PC del dueño.
- **Desactivar una cuenta o cambiarle el rol** tarda hasta 30 segundos en notarse en una sesión abierta: es lo que el gateway recuerda cada cuenta. El menú del panel no cambia con el rol nuevo hasta volver a entrar.
- **Entrar y Crear cuenta van centradas** y comparten el mismo ancho (`web/src/components/cuenta/Entrar.tsx`): si cambia una, cambia la otra.
- **PostgreSQL 19**, no 18: la copia del programa principal sale de un servidor 19 y `pg_restore` 18 no la lee.
- **El núcleo no recibe datos nuevos de BSD** si `APUESTAS_BSD_KEY` está vacía en el `.env`. La clave del dueño comparte cupo con el programa principal.

## Detalles menores por resolver

De las revisiones independientes de los planes 1 y 2; los demás fallos que encontraron están corregidos.

- Los errores de cuentas, de apuestas y del gateway, y «Combinada de 2 selecciones», salen en español aunque el panel esté en inglés.
- «Mis apuestas» deja una transacción abierta mientras pregunta la banca. Si ms-usuarios se cuelga (no si se apaga), espera 25 segundos.
- No se puede borrar ni corregir una apuesta registrada. El programa principal tampoco lo permite.
- **De la descarga, para la etapa 3:** BSD manda suplentes sin identificador y el núcleo los une en un solo jugador; un partido con dos corta la descarga. En el programa principal está corregido (commit `b73ca87`); aquí no, y solo se nota si hay clave de BSD en el `.env`.
- `web/.env.example` viene del programa principal y apunta a su API (`127.0.0.1:8000`). Aquí el panel se construye con Docker y no lo usa.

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
| 16-12-2026 | Se borra del núcleo lo que estaba apagado (agentes, capturas, Telegram y MCP) y el historial de aciertos empieza de cero |

## La PC del dueño

- Docker Desktop 4.103.0 **con el motor Docker VMM**: WSL está deshabilitado y no hace falta. Comprobado el 16-12-2026: descarga imágenes, abre puertos y sale a internet.
- Está en `%LOCALAPPDATA%\Programs\DockerDesktop`. Si una terminal no encuentra `docker-credential-desktop`, falta en el PATH su carpeta `resources\bin`.
- Su máquina virtual viene con 2 GB de memoria; está subida a 6 GB.

## Siguiente paso

1. Escribir el plan de la etapa 3 (Carga de datos) y que el dueño lo apruebe.
2. Ejecutarlo tarea por tarea.
3. Etapa 4: cierre, con capturas y guion de la demostración.
