"use client";

import { type FormEvent, useState } from "react";
import { BancaForm } from "@/components/cuenta/BancaForm";
import { Aviso, AYUDA_CLAVE, Campo, mensajes } from "@/components/cuenta/Campo";
import { Button, ErrorNote, Loading, PageTitle, Section } from "@/components/ui";
import { type ApiError, put, useApi } from "@/lib/api";
import { dateTimeLima } from "@/lib/format";
import { tr } from "@/lib/i18n";
import { clearSession } from "@/lib/session";
import type { Perfil } from "@/lib/types";

export function MiCuenta() {
  const { data: p, error, mutate } = useApi<Perfil>("/api/usuarios/me");
  const guardado = (n: Perfil) => mutate(n, { revalidate: false });
  return (
    <>
      <PageTitle
        title={tr("Mi cuenta", "My account")}
        sub={
          p && (
            <>
              <b className="text-tinta">{p.nombre_usuario}</b> · {p.rol === "ADMIN" ? tr("Administrador", "Administrator") : tr("Apostador", "Bettor")} ·{" "}
              {tr("desde el", "since")} {dateTimeLima(p.creado_en)}
            </>
          )
        }
        actions={<Button onClick={clearSession}>{tr("Cerrar sesión", "Sign out")}</Button>}
      />
      {error ? (
        <ErrorNote error={error} onRetry={() => mutate()} />
      ) : !p ? (
        <Loading lines={4} />
      ) : (
        <div className="grid gap-x-12 lg:grid-cols-2">
          <div>
            <Correo perfil={p} onSaved={guardado} />
            <Banca perfil={p} onSaved={guardado} />
          </div>
          <Clave usuario={p.nombre_usuario} />
        </div>
      )}
    </>
  );
}

function useGuardar() {
  const [state, setState] = useState<{ busy: boolean; ok: boolean; error: ApiError | null }>({ busy: false, ok: false, error: null });
  async function guardar(accion: () => Promise<void>) {
    setState({ busy: true, ok: false, error: null });
    try {
      await accion();
      setState({ busy: false, ok: true, error: null });
    } catch (e) {
      setState({ busy: false, ok: false, error: e as ApiError });
    }
  }
  return { ...state, guardar };
}

function Correo({ perfil, onSaved }: { perfil: Perfil; onSaved: (p: Perfil) => void }) {
  const [correo, setCorreo] = useState(perfil.correo);
  const { busy, ok, error, guardar } = useGuardar();
  const m = mensajes(error, ["correo"]);
  function onSubmit(e: FormEvent) {
    e.preventDefault();
    guardar(async () => {
      const nuevo = await put<Perfil>("/api/usuarios/me", { correo });
      setCorreo(nuevo.correo);
      onSaved(nuevo);
    });
  }
  return (
    <Section title={tr("Correo", "Email")}>
      <form onSubmit={onSubmit} className="max-w-md space-y-4">
        {m.general && <Aviso>{m.general}</Aviso>}
        <Campo label={tr("Correo", "Email")} type="email" error={m.de("correo")} value={correo} onChange={setCorreo} autoComplete="email" required />
        <Button type="submit" disabled={busy || correo === perfil.correo}>
          {tr("Guardar correo", "Save email")}
        </Button>
        {ok && correo === perfil.correo && <Aviso ok>{tr("Correo guardado.", "Email saved.")}</Aviso>}
      </form>
    </Section>
  );
}

function Banca({ perfil, onSaved }: { perfil: Perfil; onSaved: (p: Perfil) => void }) {
  const [ok, setOk] = useState(false);
  return (
    <Section
      title={tr("Banca", "Bankroll")}
      intro={tr(
        "El dinero con el que empiezas a apostar. De aquí salen el importe sugerido y los avisos de pérdida.",
        "The money you start betting with. The suggested stake and the loss warnings come from it.",
      )}
    >
      <BancaForm
        banca={perfil.banca}
        moneda={perfil.moneda}
        onSaved={(p) => {
          onSaved(p);
          setOk(true);
        }}
      />
      {ok && (
        <div className="mt-4 max-w-md">
          <Aviso ok>{tr("Banca guardada.", "Bankroll saved.")}</Aviso>
        </div>
      )}
    </Section>
  );
}

const VACIA = { clave_actual: "", clave: "", clave_repetida: "" };

function Clave({ usuario }: { usuario: string }) {
  const [d, setD] = useState(VACIA);
  const { busy, ok, error, guardar } = useGuardar();
  const m = mensajes(error, Object.keys(VACIA));
  const poner = (campo: keyof typeof VACIA) => (valor: string) => setD((x) => ({ ...x, [campo]: valor }));
  function onSubmit(e: FormEvent) {
    e.preventDefault();
    guardar(async () => {
      await put("/api/usuarios/me/clave", d);
      setD(VACIA);
    });
  }
  return (
    <Section title={tr("Contraseña", "Password")}>
      <form onSubmit={onSubmit} className="max-w-md space-y-4">
        {m.general && <Aviso>{m.general}</Aviso>}
        {/* Para que el gestor de contraseñas sepa de qué cuenta es */}
        <input type="text" name="username" autoComplete="username" value={usuario} readOnly hidden />
        <Campo label={tr("Contraseña actual", "Current password")} type="password" error={m.de("clave_actual")} value={d.clave_actual} onChange={poner("clave_actual")} autoComplete="current-password" required />
        <Campo label={tr("Contraseña nueva", "New password")} type="password" hint={AYUDA_CLAVE()} error={m.de("clave")} value={d.clave} onChange={poner("clave")} autoComplete="new-password" required />
        <Campo label={tr("Repite la nueva", "Repeat the new one")} type="password" error={m.de("clave_repetida")} value={d.clave_repetida} onChange={poner("clave_repetida")} autoComplete="new-password" required />
        <Button type="submit" disabled={busy}>
          {tr("Cambiar contraseña", "Change password")}
        </Button>
        {ok && <Aviso ok>{tr("Contraseña cambiada.", "Password changed.")}</Aviso>}
      </form>
    </Section>
  );
}
