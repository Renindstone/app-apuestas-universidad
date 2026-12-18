# Web dashboard

**English** · [Español](README.es.md)

Visual interface of Popepo-Bet (Next.js + TypeScript + Tailwind, charts with ECharts). In Spanish or English (ES / EN switch in the header), with times shown in Lima time.

Every text carries both versions where it's used: `tr("Hoy", "Today")` (`src/lib/i18n.tsx`), also in `format.ts` and `markets.ts`. What the API sends arrives already translated (the dashboard sends `Accept-Language`).

It only talks to the gateway (`http://localhost:8080`) and requires signing in. It starts with everything else: [main README](../README.md) (in Spanish).

## Structure

- `src/app/`: one folder per page (`/`, `/partidos`, `/partidos/[id]`, `/sorpresas`, `/evaluar`, `/rendimiento`, `/entrar`, `/crear-cuenta`, `/cuenta` and, for the ADMIN only, `/datos` and `/usuarios`).
- `src/components/`: each page's view and the shared pieces (`ui.tsx`, `Chart.tsx` with ECharts, `PenMark.tsx`). `ConSesion.tsx` sends anyone not signed in to the login page.
- `src/lib/`: API client (`api.ts`, with SWR), the session (`session.ts`), response types (`types.ts`), number and date formatting (`format.ts`) and market names (`markets.ts`).

## Commands

```bash
npm run dev -- -p 8090   # development at http://localhost:8090; stop the "panel" container first
npm run build   # production build
npm run lint
npm test
```
