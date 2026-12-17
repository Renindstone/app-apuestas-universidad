# Estado del proyecto universitario

Última actualización: 16-12-2026. Actualízalo al terminar cada cambio.

## Dónde estamos

**Funcionan Usuarios, el gateway con JWT, Eureka, el núcleo en contenedores y el panel con cuentas.** Es el [plan 1](plan-1-usuarios-y-gateway.md) entero. La apuesta del día, mis apuestas y la descarga de datos siguen dentro del núcleo hasta las etapas 2 y 3.

| Etapa | Estado |
|---|---|
| Diseño | Aprobado |
| 0. Contenedores | Terminada |
| 1. Usuarios y gateway | Terminada |
| 2. Apuestas | [Plan escrito](plan-2-apuestas.md), a la espera del visto bueno del dueño |
| 3. Carga de datos | Sin plan todavía |
| 4. Cierre | Sin empezar |

## Qué conviene saber

- **La banca** existe ya en ms-usuarios (`PUT /me/banca`), pero el panel sigue usando la del núcleo en «Mis apuestas». Pasa a ms-usuarios en la etapa 2.
- **La IA está apagada** (`ia_disponible=False`): las capturas y las notas de Claude dependen de la PC del dueño y no caben en un contenedor. El panel las esconde.
- **Desactivar una cuenta o cambiarle el rol** tarda hasta 30 segundos en notarse en una sesión abierta: es lo que el gateway recuerda cada cuenta. El menú del panel no cambia con el rol nuevo hasta volver a entrar.
- **PostgreSQL 19**, no 18: la copia del programa principal sale de un servidor 19 y `pg_restore` 18 no la lee.
- **El núcleo no recibe datos nuevos de BSD** si `APUESTAS_BSD_KEY` está vacía en el `.env`. La clave del dueño comparte cupo con el programa principal.

## Detalles menores por resolver

De la revisión independiente del plan 1; los demás fallos que encontró están corregidos.

- Los errores de cuentas y del gateway salen en español aunque el panel esté en inglés.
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

## La PC del dueño

- Docker Desktop 4.103.0 **con el motor Docker VMM**: WSL está deshabilitado y no hace falta. Comprobado el 16-12-2026: descarga imágenes, abre puertos y sale a internet.
- Está en `%LOCALAPPDATA%\Programs\DockerDesktop`. Si una terminal no encuentra `docker-credential-desktop`, falta en el PATH su carpeta `resources\bin`.
- Su máquina virtual viene con 2 GB de memoria; está subida a 6 GB.

## Siguiente paso

1. Que el dueño apruebe el [plan 2](plan-2-apuestas.md). Hay que preguntarle por la tabla «Decisiones de este plan».
2. Ejecutarlo tarea por tarea.
3. Lo mismo con la etapa 3 (Carga de datos).
