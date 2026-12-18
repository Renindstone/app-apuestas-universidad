# Panel web

[English](README.md) · **Español**

Interfaz visual de App Apuestas (Next.js + TypeScript + Tailwind, gráficas con ECharts). En español o inglés (selector ES / EN de la cabecera) y con las horas en hora de Lima.

Cada texto lleva sus dos versiones donde se usa: `tr("Hoy", "Today")` (`src/lib/i18n.tsx`), también en `format.ts` y `markets.ts`. Lo que manda la API llega ya traducido (el panel envía `Accept-Language`).

Habla solo con el gateway (`http://localhost:8080`) y pide iniciar sesión. Se arranca con todo lo demás: [README principal](../README.md).

## Estructura

- `src/app/`: una carpeta por página (`/`, `/partidos`, `/partidos/[id]`, `/sorpresas`, `/evaluar`, `/rendimiento`, `/entrar`, `/crear-cuenta`, `/cuenta` y, solo para el ADMIN, `/datos` y `/usuarios`).
- `src/components/`: la vista de cada página y las piezas comunes (`ui.tsx`, `Chart.tsx` con ECharts, `PenMark.tsx`). `ConSesion.tsx` manda al login a quien no ha entrado.
- `src/lib/`: cliente de la API (`api.ts`, con SWR), la sesión (`session.ts`), tipos de las respuestas (`types.ts`), formato de cifras y fechas (`format.ts`) y nombres de mercados (`markets.ts`).

## Comandos

```bash
npm run dev -- -p 8090   # desarrollo en http://localhost:8090; antes, apaga el contenedor «panel»
npm run build   # compilación de producción
npm run lint
npm test
```
