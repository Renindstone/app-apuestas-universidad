# Estado del proyecto universitario

Última actualización: 18-12-2026. Actualízalo al terminar cada cambio.

## Dónde estamos

**La migración está terminada: no queda nada por programar.** Lo que sigue son mejoras, y solo si el dueño las pide.

**Funcionan los tres microservicios: Usuarios, Apuestas y Carga de datos**, con el gateway, Eureka, el núcleo y el panel. Son el [plan 1](plan-1-usuarios-y-gateway.md), el [plan 2](plan-2-apuestas.md) y el [plan 3](plan-3-carga-de-datos.md). Para la clase está el [guion de la demostración](demostracion.md), con capturas.

| Etapa | Estado |
|---|---|
| Diseño | Aprobado |
| 0. Contenedores | Terminada |
| 1. Usuarios y gateway | Terminada |
| 2. Apuestas | Terminada |
| 3. Carga de datos | Terminada |
| 4. Cierre | Terminada. Hecho el guion, para los 10 minutos que tiene el dueño. Le piden un informe: está escrito con el formato de la UNU, en un Word suyo fuera del repositorio. Falta que ponga la fecha |

## Qué conviene saber

- **El núcleo ya no sabe de usuarios ni de apuestas.** Se borraron también las capturas, la mesa de agentes, las notas de Claude, Telegram y MCP (decisión del dueño). Siguen en el programa principal y en el historial de git, antes del commit `6f57834`.
- **El núcleo ya no descarga datos** (17-12-2026). Todo llega por lotes de ms-carga-datos. Solo sale a internet a por los escudos. Ya no existen `apuestas worker`, `apuestas ingest` ni el contenedor `nucleo-worker`.
- **La clave de BSD la tiene solo ms-carga-datos.**
- **Un apagón a mitad de una descarga no rompe nada** (pasó el 16-12-2026 y se comprobó): al arrancar, la da por interrumpida, la repite y vuelve a pedir los archivos que quedaron a medias.
- **El historial de aciertos empezó de cero el 16-12-2026.**
- **El corte** está en `x-corte` de `infra/docker-compose.yml`, y lo leen el núcleo y ms-apuestas.
- **Si un servicio está apagado**, la primera petición espera 2 a 4 segundos y las siguientes no: se deja de preguntar durante 10.
- **Las tablas de los tres microservicios se crean solas, pero no cambian solas:** si una tabla con datos necesita una columna nueva, hará falta Alembic.
- **Copias de las bases**, solo en la PC del dueño, en `var/backups/`: `nucleo-antes-sin-apuestas.dump`, `nucleo-antes-sin-descargas.dump`, y `usuarios-` y `apuestas-antes-borrar-pruebas.dump`.
- **Solo existe la cuenta `admin`** desde el 17-12-2026: se borraron las de prueba con permiso del dueño. `infra/probar.sh` deja una cuenta `prueba…` desactivada y su apuesta cada vez; si ensucian «Usuarios», pide permiso antes de borrarlas.
- **Esta es la rama por defecto del repositorio en GitHub** desde el 18-12-2026 (lo pidió el dueño). Antes lo era la entrega anterior, `universidad/microservicios`, que sigue ahí sin cambios.
- **Desactivar una cuenta o cambiarle el rol** tarda hasta 30 segundos en notarse en una sesión abierta: es lo que el gateway recuerda cada cuenta. El menú del panel no cambia con el rol nuevo hasta volver a entrar.
- **Entrar y Crear cuenta van centradas** y comparten el mismo ancho (`web/src/components/cuenta/Entrar.tsx`): si cambia una, cambia la otra.
- **PostgreSQL 19**, no 18: la copia del programa principal sale de un servidor 19 y `pg_restore` 18 no la lee.
- **BSD:** la clave del `.env` es la misma que usa el programa principal, que gasta unas 6.000 de las 7.500 peticiones diarias en bajar su historial. Aquí el tope es de 1.200 (`BSD_MAX_DIA`) y solo se baja lo del día y hasta 40 partidos recientes sin detalle. El historial viene de una copia.

## Detalles menores por resolver

De las revisiones independientes de los planes 1, 2 y 3; los demás fallos que encontraron están corregidos.

- Los errores de cuentas, de apuestas y del gateway, y «Combinada de 2 selecciones», salen en español aunque el panel esté en inglés.
- No se puede borrar ni corregir una apuesta registrada. El programa principal tampoco lo permite.
- Carga de datos:
  - Si al encender la PC falla el entrenamiento, la previa de las 08:30 no se recupera en esa vuelta.
  - Una sincronización interrumpida puede verse «en marcha» unos segundos, si otra tarea tiene el turno.
  - «Se sincronizó hace poco…», «Ya se están descargando datos…» y los motivos de fallo salen en español con el panel en inglés.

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
| 16-12-2026 | Aprobado el plan de Carga de datos: el núcleo deja de descargar y OddsPapi se queda fuera |
| 16-12-2026 | Se borra del núcleo lo que estaba apagado (agentes, capturas, Telegram y MCP) y el historial de aciertos empieza de cero |

## La PC del dueño

- Docker Desktop 4.103.0 **con el motor Docker VMM**: WSL está deshabilitado y no hace falta. Comprobado el 16-12-2026: descarga imágenes, abre puertos y sale a internet.
- **Al reiniciar la PC, Docker Desktop no se abre solo.** Al abrirlo, los contenedores vuelven por sí mismos; `pruebas-db`, la base de las pruebas, no: `docker start pruebas-db`.
- Está en `%LOCALAPPDATA%\Programs\DockerDesktop`. Si una terminal no encuentra `docker-credential-desktop`, falta en el PATH su carpeta `resources\bin`.
- Su máquina virtual viene con 2 GB de memoria; está subida a 6 GB.

## Siguiente paso

El dueño revisa la portada del informe, le pone la fecha y ensaya la demostración una vez.

Si cambia el panel, hay que repetir las capturas de `docs/universidad/capturas/`, y también las del informe. Se hicieron con un navegador sin ventana (`playwright-core`, que ya está en `web/`) a 1280 × 860, con una cuenta `ana.demo` de banca 500 creada para eso, siguiendo los pasos del guion. Los programas que las tomaron están en `.superpowers/` de la PC del dueño (`capturas.sh`), que no se sube.
