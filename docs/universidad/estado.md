# Estado del proyecto universitario

Última actualización: 16-12-2026. Actualízalo al terminar cada cambio.

## Dónde estamos

**Diseño propuesto, a la espera de que el dueño lo apruebe** ([diseno.md](diseno.md)). La rama contiene el programa principal tal como estaba en `Popepo-Bet` v0.11.0 (commit `e9d9cb7`) y estos documentos. **Aún no existe ningún microservicio, ni `servicios/` ni `infra/`.**

| Etapa | Estado |
|---|---|
| Diseño | Propuesto |
| 0. Contenedores | Sin empezar; falta Docker Desktop en la PC del dueño |
| 1. Usuarios y gateway | Sin empezar |
| 2. Apuestas | Sin empezar |
| 3. Carga de datos | Sin empezar |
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

## Siguiente paso

1. El dueño revisa el diseño, sobre todo lo marcado con **(propuesta)**.
2. El dueño instala Docker Desktop (pide permisos de administrador y activar WSL).
3. Con su aprobación: plan de trabajo y etapa 0.
