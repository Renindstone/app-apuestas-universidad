# Proyecto universitario (Popepo-Bet con 3 microservicios): guía para Claude

La guía completa para cualquier IA está en `AGENTS.md` (se importa aquí). El estado del proyecto y el trabajo pendiente están en `docs/universidad/estado.md`.

@AGENTS.md

## Solo para Claude

- Este proyecto no tiene herramientas MCP. Si ves unas llamadas `apuestas`, son del **programa principal** y miran su base: aquí no sirven para comprobar un cambio.
- Al terminar cada cambio, actualiza `docs/universidad/estado.md` y el `README.md` del servicio que tocaste. En esta rama la documentación nueva va solo en español.

## Qué skill usar

El dueño no nombra skills: elige tú según la tarea y dilo en una línea («Uso X para Y»). Las skills `superpowers:` y `ecc:` son plugins de la PC del dueño; si una no está instalada, sigue sin ella. Las del proyecto (`.claude/skills/`) están siempre.

| Tarea | Skill |
|---|---|
| Cambio corto y claro (un texto, un valor, un arreglo de pocas líneas) | Ninguna: hazlo directo, con su prueba si hay lógica nueva |
| Idea nueva o pedido que aún no está definido | `superpowers:brainstorming` |
| Trabajo largo (varios archivos o varios pasos) | `superpowers:writing-plans` y después `superpowers:executing-plans` |
| Algo falla o da un resultado raro | `superpowers:systematic-debugging` |
| Lógica nueva en `servicios/` o en `src/` | `superpowers:test-driven-development` |
| API (`servicios/*/app/main.py` o `src/apuestas/api/`) | `ecc:fastapi-patterns` |
| Base de datos | `ecc:postgres-patterns`. Alembic solo lo usa el núcleo: `ecc:database-migrations`. Antes de borrar o cambiar datos, `pg_dump` a `var/backups/` |
| Aspecto del panel (`web/`): colores, fuentes, componentes, celular | `disenio-panel`, con los cambios que dice su aviso del principio |
| Comprobar que un cambio del panel se ve bien | Ninguna: ábrelo en http://localhost:8090 (cómo, en «Comandos» de `AGENTS.md`). `run-app-apuestas` es del programa principal y usa sus puertos: **no la uses aquí** |
| Revisar código antes de subirlo (cambios grandes) | `ecc:python-review` en `servicios/` y `src/`, `ecc:react-review` en `web/` |
| Claves, JWT, permisos, datos personales o algo que se publica | `ecc:security-review` (reglas 5, 6 y 7 de `AGENTS.md`) |
| Modelo estadístico | Sin skill, y solo si el dueño lo pide: `apuestas backtest`, con las cifras de antes y después en `docs/es/modelos.md` |
| Antes de decir que algo está hecho | `superpowers:verification-before-completion` |

## graphify

Si existe `graphify-out/` (no se sube al repositorio), hay un grafo de conocimiento del código con nodos centrales, comunidades y relaciones entre archivos.

- Cuando exista `graphify-out/graph.json`, ejecuta `graphify query "<pregunta>"` antes del primer grep o lectura de código, y pon esta regla en el prompt de cada subagente que explore código. Lee archivos solo en las líneas que el grafo o una lectura anterior ya ubicaron. Usa `graphify path "<A>" "<B>"` para relaciones y `graphify explain "<concepto>"` para conceptos.
- Si existe `graphify-out/wiki/index.md`, úsalo para navegar en lugar de recorrer el código.
- Lee `graphify-out/GRAPH_REPORT.md` solo para revisar la arquitectura completa o si query/path/explain no bastan.
- Después de modificar código, ejecuta `graphify update .` (solo AST, sin coste de API).
