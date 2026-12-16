"use client";

import { useState } from "react";
import { Aviso, Campo } from "@/components/cuenta/Campo";
import { Button, Empty, ErrorNote, Loading, PageTitle, Tag } from "@/components/ui";
import { type ApiError, patch, useApi } from "@/lib/api";
import { dateTimeLima, int } from "@/lib/format";
import { tr } from "@/lib/i18n";
import { type Rol, useSession } from "@/lib/session";
import type { PaginaUsuarios, Perfil } from "@/lib/types";

export function Usuarios() {
  const [buscar, setBuscar] = useState("");
  const [pagina, setPagina] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const yo = useSession()?.usuario.id;
  const lista = useApi<PaginaUsuarios>(`/api/usuarios?pagina=${pagina}&buscar=${encodeURIComponent(buscar.trim())}`, { keepPreviousData: true });
  const d = lista.data;
  const paginas = d ? Math.max(1, Math.ceil(d.total / d.por_pagina)) : 1;

  async function cambiar(u: Perfil, cambio: { activo?: boolean; rol?: Rol }) {
    setError(null);
    try {
      await patch(`/api/usuarios/${u.id}`, cambio);
    } catch (e) {
      setError((e as ApiError).message);
    }
    await lista.mutate();
  }

  return (
    <div className="pb-12">
      <PageTitle title={tr("Usuarios", "Users")} sub={d && tr(`${int(d.total)} ${d.total === 1 ? "cuenta" : "cuentas"}`, `${int(d.total)} ${d.total === 1 ? "account" : "accounts"}`)} />
      <div className="mb-5 max-w-md">
        <Campo
          label={tr("Buscar por usuario o correo", "Search by username or email")}
          type="search"
          value={buscar}
          onChange={(v) => {
            setBuscar(v);
            setPagina(1);
          }}
        />
      </div>
      {error && <Aviso>{error}</Aviso>}
      {lista.error ? (
        <ErrorNote error={lista.error} onRetry={() => lista.mutate()} />
      ) : !d ? (
        <Loading lines={5} />
      ) : d.usuarios.length === 0 ? (
        <Empty>{tr("Ninguna cuenta coincide. Prueba con otra búsqueda.", "No account matches. Try another search.")}</Empty>
      ) : (
        <ul className="divide-y divide-regla-suave border-t-[3px] border-tinta">
          {d.usuarios.map((u) => (
            <Fila key={u.id} u={u} esYo={u.id === yo} onChange={(c) => cambiar(u, c)} />
          ))}
        </ul>
      )}
      {paginas > 1 && (
        <nav aria-label={tr("Páginas", "Pages")} className="mt-5 flex items-center gap-4 text-interfaz">
          <Button disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>
            {tr("Anterior", "Previous")}
          </Button>
          <span className="num">{tr(`Página ${pagina} de ${paginas}`, `Page ${pagina} of ${paginas}`)}</span>
          <Button disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>
            {tr("Siguiente", "Next")}
          </Button>
        </nav>
      )}
    </div>
  );
}

/** Una cuenta: en escritorio, una fila; en el celular, una ficha */
function Fila({ u, esYo, onChange }: { u: Perfil; esYo: boolean; onChange: (c: { activo?: boolean; rol?: Rol }) => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [confirmar, setConfirmar] = useState(false);
  async function hacer(c: { activo?: boolean; rol?: Rol }) {
    setBusy(true);
    setConfirmar(false);
    await onChange(c);
    setBusy(false);
  }
  return (
    <li className="grid gap-x-6 gap-y-3 py-3.5 text-interfaz sm:grid-cols-[minmax(0,1fr)_auto_7rem_15rem] sm:items-center">
      <div className="min-w-0">
        <p className="font-bold break-words">{u.nombre_usuario}</p>
        <p className="text-nota break-words text-grafito">
          {u.correo} · {u.ultimo_acceso ? tr(`entró el ${dateTimeLima(u.ultimo_acceso)}`, `last seen ${dateTimeLima(u.ultimo_acceso)}`) : tr("nunca ha entrado", "never signed in")}
        </p>
      </div>
      {esYo ? (
        <span className="text-grafito">{tr("Administrador", "Administrator")}</span>
      ) : (
        <label className="flex items-center gap-2">
          <span className="text-nota text-grafito sm:sr-only">{tr(`Rol de ${u.nombre_usuario}`, `Role of ${u.nombre_usuario}`)}</span>
          <select value={u.rol} disabled={busy} onChange={(e) => hacer({ rol: e.target.value as Rol })} className="h-10 border border-regla bg-hoja px-2 text-tinta focus:border-boli">
            <option value="APOSTADOR">{tr("Apostador", "Bettor")}</option>
            <option value="ADMIN">{tr("Administrador", "Administrator")}</option>
          </select>
        </label>
      )}
      <div>{u.activo ? <Tag tone="boli">{tr("Activa", "Active")}</Tag> : <Tag tone="rojo">{tr("Desactivada", "Disabled")}</Tag>}</div>
      <div className="flex flex-wrap gap-2 sm:justify-end">
        {esYo ? (
          <span className="text-nota text-grafito">{tr("Eres tú", "This is you")}</span>
        ) : !u.activo ? (
          <Button disabled={busy} onClick={() => hacer({ activo: true })}>
            {tr("Activar", "Enable")}
          </Button>
        ) : confirmar ? (
          <>
            <Button variant="primary" disabled={busy} onClick={() => hacer({ activo: false })}>
              {tr("Sí, desactivar", "Yes, disable")}
            </Button>
            <Button onClick={() => setConfirmar(false)}>{tr("No", "No")}</Button>
          </>
        ) : (
          <Button disabled={busy} onClick={() => setConfirmar(true)}>
            {tr("Desactivar", "Disable")}
          </Button>
        )}
      </div>
    </li>
  );
}
