"use client";

import { type ReactNode, useState } from "react";
import { Button, Empty, ErrorNote, Figure, Loading, PageTitle, Section, Tag } from "@/components/ui";
import { type ApiError, post, useApi } from "@/lib/api";
import { ago, dateTimeLima, int, pct, shortDate, todayLima } from "@/lib/format";
import { tr } from "@/lib/i18n";
import type { CargaStatus, DataStatus, Ejecuciones, SyncStatus } from "@/lib/types";

const sources = (): Record<string, { name: string; what: string }> => ({
  fdco: {
    name: "football-data.co.uk",
    what: tr("Resultados, estadísticas y cuotas de bet365, Pinnacle y Betfair", "Results, stats and odds from bet365, Pinnacle and Betfair"),
  },
  bsd: {
    name: "Bzzoiro Sports Data (BSD)",
    what: tr(
      "Calendario, alineaciones, lesiones, sanciones, árbitros y estadísticas de jugadores",
      "Fixtures, line-ups, injuries, suspensions, referees and player stats",
    ),
  },
});

const STALE_HOURS = 48;

function statusTag(status: string, finishedAt: string | null) {
  if (status === "running") return <Tag tone="tarjeta">{tr("En curso", "Running")}</Tag>;
  if (status !== "ok") return <Tag tone="rojo">{tr("Falló", "Failed")}</Tag>;
  const hours = finishedAt ? (Date.now() - new Date(finishedAt).getTime()) / 3.6e6 : Infinity;
  if (hours > STALE_HOURS) return <Tag tone="tarjeta">{tr("Desactualizada", "Out of date")}</Tag>;
  return <Tag tone="boli">{tr("Al día", "Up to date")}</Tag>;
}

/** Flechas en círculo: volver a descargar */
function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className={`size-4 ${spinning ? "animate-spin motion-reduce:animate-none" : ""}`}
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
      <path d="M21 3v5h-5" />
    </svg>
  );
}

/** Botón de Datos para forzar la sincronización de las fuentes gratuitas, con el paso en curso o el resultado. */
function SyncButton({ sync, onChange }: { sync: SyncStatus | undefined; onChange: (st: SyncStatus) => void }) {
  const [starting, setStarting] = useState(false);
  const [refused, setRefused] = useState<string | null>(null);
  const running = !!sync?.running;
  const waiting = !running && !!sync?.next_allowed_at;

  async function start() {
    setStarting(true);
    setRefused(null);
    try {
      onChange(await post<SyncStatus>("/api/carga/sincronizaciones", {}));
    } catch (e) {
      setRefused((e as ApiError).message);
    } finally {
      setStarting(false);
    }
  }

  const note = refused
    ? { text: refused, tone: "text-rojo" }
    : running
      ? {
          text: tr(
            `Paso ${(sync?.done_steps ?? 0) + 1} de ${sync?.total_steps}: ${sync?.step ?? ""}`,
            `Step ${(sync?.done_steps ?? 0) + 1} of ${sync?.total_steps}: ${sync?.step ?? ""}`,
          ),
          tone: "text-grafito",
        }
      : sync?.error
        ? { text: sync.error, tone: "text-rojo" }
        : sync?.finished_at
          ? {
              text: tr(
                `Sincronizado ${ago(sync.finished_at)}${waiting ? `; puedes volver a hacerlo ${ago(sync.next_allowed_at)}` : ""}.`,
                `Synced ${ago(sync.finished_at)}${waiting ? `; you can do it again ${ago(sync.next_allowed_at)}` : ""}.`,
              ),
              tone: "text-grafito",
            }
          : null;

  return (
    <div className="flex flex-col items-start gap-1 sm:items-end">
      <Button onClick={start} disabled={running || starting || waiting}>
        <RefreshIcon spinning={running || starting} />
        {running ? tr("Sincronizando…", "Syncing…") : tr("Sincronizar", "Sync")}
      </Button>
      {note && (
        <p role="status" aria-live="polite" className={`max-w-xs text-nota sm:text-right ${note.tone}`}>
          {note.text}
        </p>
      )}
    </div>
  );
}

function daysSince(day: string): number {
  const [y, m, d] = day.split("-").map(Number);
  const [ty, tm, td] = todayLima().split("-").map(Number);
  return Math.round((Date.UTC(ty, tm - 1, td) - Date.UTC(y, m - 1, d)) / 864e5);
}

export function DatosView() {
  // Mientras se sincroniza, el avance se mira cada pocos segundos; después, cada minuto
  const sync = useApi<SyncStatus>("/api/carga/sincronizaciones/actual", {
    refreshInterval: (d) => (d?.running ? 3_000 : d?.next_allowed_at ? 30_000 : 60_000),
  });
  const syncing = !!sync.data?.running;
  const cada = syncing ? 5_000 : 60_000;

  return (
    <>
      <PageTitle
        title={tr("Estado de los datos", "Data status")}
        sub={tr(
          "Cuándo se actualizó cada fuente y con qué datos trabaja el modelo. Se refresca cada minuto.",
          "When each source was last updated and what data the model works with. It refreshes every minute.",
        )}
      />
      {/* Cada parte es de un servicio: si uno está apagado, se ve el resto */}
      <Fuentes cada={cada} sync={<SyncButton sync={sync.data} onChange={(st) => sync.mutate(st, { revalidate: false })} />} />
      <Descargas cada={cada} />
      <BaseDeDatos cada={cada} />
      <Servicios />
    </>
  );
}

/** Las fuentes, los lotes en espera y el cupo de BSD: de ms-carga-datos */
function Fuentes({ cada, sync }: { cada: number; sync: ReactNode }) {
  const { data: s, error, mutate } = useApi<CargaStatus>("/api/carga/estado", { refreshInterval: cada });
  const SOURCES = sources();
  return (
    <Section
      title={tr("Fuentes", "Sources")}
      intro={tr(
        "Última descarga de cada fuente. Si una falla, la otra sigue. «Sincronizar» baja ahora lo de las 05:30 y las 08:30 y reentrena el modelo: tarda unos minutos.",
        "Latest download from each source. If one fails, the other carries on. “Sync” downloads now the 05:30 and 08:30 runs and retrains the model: it takes a few minutes.",
      )}
      actions={sync}
    >
      {error ? (
        <ErrorNote error={error} onRetry={() => mutate()} />
      ) : !s ? (
        <Loading lines={4} />
      ) : (
        <>
          {Object.keys(s.sources).length === 0 && <Empty>{tr("Todavía no se ha descargado nada. Pulsa «Sincronizar».", "Nothing has been downloaded yet. Press “Sync”.")}</Empty>}
          <ul className="divide-y divide-regla-suave text-interfaz">
            {Object.entries(s.sources).map(([key, src]) => (
              <li key={key} className="grid gap-x-6 gap-y-1 py-3 sm:grid-cols-[minmax(0,1fr)_12rem_minmax(0,12rem)]">
                <div>
                  <p className="font-semibold">{SOURCES[key]?.name ?? key}</p>
                  {SOURCES[key] && <p className="text-nota text-grafito">{SOURCES[key].what}</p>}
                </div>
                <div>
                  {statusTag(src.status, src.finished_at)}
                  {src.reason && <p className="mt-1 text-nota text-grafito">{src.reason}</p>}
                </div>
                <div className="num">
                  {src.finished_at ? (
                    <>
                      {dateTimeLima(src.finished_at)}
                      <span className="block text-nota text-grafito">{ago(src.finished_at)}</span>
                    </>
                  ) : (
                    <span className="text-grafito">{tr("Aún no termina", "Not finished yet")}</span>
                  )}
                  {src.status === "error" && src.last_ok && (
                    <span className="mt-1 block text-nota text-grafito">
                      {tr("Último dato bueno:", "Last good data:")} {dateTimeLima(src.last_ok)} ({ago(src.last_ok)})
                    </span>
                  )}
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-6 grid grid-cols-2 gap-x-8 gap-y-6 sm:grid-cols-3">
            <Figure
              value={int(s.lots.pending)}
              label={s.lots.pending ? tr("lotes en espera: se entregan solos", "batches waiting: delivered on their own") : tr("lotes en espera", "batches waiting")}
            />
            {s.lots.failed > 0 && <Figure value={int(s.lots.failed)} label={tr("lotes que el núcleo rechazó", "batches the core rejected")} tone="rojo" />}
            {s.bsd ? (
              <Figure
                value={int(s.bsd.used)}
                label={tr(`peticiones a BSD hoy, de ${int(s.bsd.limit)}`, `BSD requests today, of ${int(s.bsd.limit)}`)}
                tone={s.bsd.used >= s.bsd.limit ? "rojo" : undefined}
              />
            ) : (
              <p className="max-w-xs text-nota text-grafito">
                {tr("Sin clave de BSD: no hay alineaciones, bajas ni copas.", "No BSD key: there are no line-ups, absences or cups.")}
              </p>
            )}
          </div>
        </>
      )}
    </Section>
  );
}

/** Todo lo que se ha bajado, lo último primero */
function Descargas({ cada }: { cada: number }) {
  const [pagina, setPagina] = useState(1);
  const { data: d, error, mutate } = useApi<Ejecuciones>(`/api/carga/ejecuciones?pagina=${pagina}`, { refreshInterval: cada, keepPreviousData: true });
  const paginas = d ? Math.max(1, Math.ceil(d.total / d.por_pagina)) : 1;
  return (
    <Section title={tr("Últimas descargas", "Latest downloads")}>
      {error ? (
        <ErrorNote error={error} onRetry={() => mutate()} />
      ) : !d ? (
        <Loading lines={4} />
      ) : d.ejecuciones.length === 0 ? (
        <Empty>{tr("Aún no hay ninguna.", "There are none yet.")}</Empty>
      ) : (
        <ul className="divide-y divide-regla-suave text-interfaz">
          {d.ejecuciones.map((e) => (
            <li key={e.id} className="grid gap-x-6 gap-y-1 py-2.5 sm:grid-cols-[minmax(0,1fr)_8rem_12rem_9rem] sm:items-baseline">
              <p className="min-w-0 break-words">
                <span className="font-semibold">{e.task}</span> <span className="text-nota text-grafito">{e.source === "bsd" ? "BSD" : "football-data"}</span>
                {e.reason && <span className="block text-nota text-grafito">{e.reason}</span>}
              </p>
              <div>{e.status === "ok" ? <Tag tone="boli">{tr("Bien", "OK")}</Tag> : statusTag(e.status, e.finished_at)}</div>
              <p className="num text-nota text-grafito">
                {tr(
                  `${int(e.rows)} ${e.rows === 1 ? "fila" : "filas"}, ${int(e.requests)} ${e.requests === 1 ? "petición" : "peticiones"}`,
                  `${int(e.rows)} ${e.rows === 1 ? "row" : "rows"}, ${int(e.requests)} ${e.requests === 1 ? "request" : "requests"}`,
                )}
              </p>
              <p className="num text-nota text-grafito">{dateTimeLima(e.started_at)}</p>
            </li>
          ))}
        </ul>
      )}
      {paginas > 1 && (
        <nav aria-label={tr("Páginas de descargas", "Download pages")} className="mt-5 flex items-center gap-4 text-interfaz">
          <Button disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>
            {tr("Anterior", "Previous")}
          </Button>
          <span className="num">{tr(`Página ${pagina} de ${paginas}`, `Page ${pagina} of ${paginas}`)}</span>
          <Button disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>
            {tr("Siguiente", "Next")}
          </Button>
        </nav>
      )}
    </Section>
  );
}

/** Con qué trabaja el modelo: del núcleo */
function BaseDeDatos({ cada }: { cada: number }) {
  const { data: s, error, mutate } = useApi<DataStatus>("/status", { refreshInterval: cada });
  return (
    <Section title={tr("Modelo y base de datos", "Model and database")}>
      {error ? (
        <ErrorNote error={error} onRetry={() => mutate()} />
      ) : !s ? (
        <Loading lines={2} />
      ) : (
        <div className="grid grid-cols-2 gap-x-8 gap-y-6 sm:grid-cols-3 lg:grid-cols-6">
          <Modelo asOf={s.model_as_of} />
          <Figure value={int(s.counts.matches)} label={tr("partidos", "matches")} />
          <Figure
            value={int(s.counts.matches_with_details)}
            label={tr(
              `con estadísticas detalladas (${pct(s.counts.matches_with_details / Math.max(1, s.counts.matches))})`,
              `with detailed stats (${pct(s.counts.matches_with_details / Math.max(1, s.counts.matches))})`,
            )}
          />
          <Figure value={int(s.counts.players)} label={tr("jugadores", "players")} />
          <Figure value={int(s.counts.active_absences)} label={tr("bajas activas", "current absences")} />
          <Figure value={int(s.counts.odds_rows)} label={tr("cuotas guardadas", "odds saved")} />
        </div>
      )}
    </Section>
  );
}

function Modelo({ asOf }: { asOf: string | null }) {
  if (!asOf) return <Figure value={tr("Sin entrenar", "Not trained")} label={tr("pulsa «Sincronizar»", "press “Sync”")} tone="rojo" />;
  const days = daysSince(asOf);
  return (
    <Figure
      value={shortDate(asOf)}
      label={
        days <= 0
          ? tr("modelo entrenado hoy", "model trained today")
          : tr(`modelo entrenado hace ${days} ${days === 1 ? "día" : "días"}`, `model trained ${days} ${days === 1 ? "day" : "days"} ago`)
      }
      tone={days > 7 ? "rojo" : undefined}
    />
  );
}

/** Los microservicios, según Eureka */
function Servicios() {
  const { data, error, mutate } = useApi<{ servicio: string; copias: number }[]>("/api/estado", { refreshInterval: 10_000 });
  return (
    <Section
      title={tr("Servicios", "Services")}
      intro={tr("Los microservicios que Eureka tiene registrados ahora. Se actualiza solo.", "The microservices Eureka has registered right now. It updates itself.")}
    >
      {error ? (
        <ErrorNote error={error} onRetry={() => mutate()} />
      ) : !data ? (
        <Loading lines={2} />
      ) : (
        <ul className="max-w-xl divide-y divide-regla-suave text-interfaz">
          {data.map((s) => (
            <li key={s.servicio} className="flex items-center justify-between gap-4 py-2.5">
              <span className="font-semibold">{s.servicio}</span>
              {s.copias > 0 ? (
                <Tag tone="boli">{s.copias === 1 ? tr("Encendido", "Running") : tr(`Encendido, ${s.copias} copias`, `Running, ${s.copias} copies`)}</Tag>
              ) : (
                <Tag tone="rojo">{tr("Apagado", "Off")}</Tag>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
