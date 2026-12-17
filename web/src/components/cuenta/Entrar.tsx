"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { Aviso, AYUDA_CLAVE, Campo, mensajes } from "@/components/cuenta/Campo";
import { Button, PageTitle } from "@/components/ui";
import { type ApiError, post } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { safeReturn, saveSession, type Session, useSession } from "@/lib/session";

const entrar = (nombre_usuario: string, clave: string) => post<Session>("/api/usuarios/auth/login", { nombre_usuario, clave });

/** Con sesión no hay nada que hacer aquí: vuelve a donde estaba. También es lo que lleva al panel después de entrar. */
function useVolver(): string {
  const volver = useSearchParams().get("volver");
  const router = useRouter();
  const session = useSession();
  useEffect(() => {
    if (session) router.replace(safeReturn(volver));
  }, [session, router, volver]);
  return volver ? `?volver=${encodeURIComponent(volver)}` : "";
}

/** `limpiar`: al volver aquí, Next enseña la página tal como quedó; la contraseña no debe seguir escrita */
function useEnvio(limpiar: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  async function enviar(accion: () => Promise<Session>) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const { token, usuario } = await accion();
      saveSession({ token, usuario });
      limpiar();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, enviar };
}

const enlace = "inline-flex min-h-10 items-center font-semibold text-boli underline underline-offset-4";

export function Entrar() {
  const consulta = useVolver();
  const [nombre, setNombre] = useState("");
  const [clave, setClave] = useState("");
  const { busy, error, enviar } = useEnvio(() => setClave(""));

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    enviar(() => entrar(nombre.trim(), clave));
  }
  return (
    <div className="mx-auto max-w-md pb-12">
      <PageTitle title={tr("Entrar", "Sign in")} sub={consulta && tr("Entra para continuar.", "Sign in to continue.")} />
      <form onSubmit={onSubmit} className="space-y-4">
        {error && <Aviso>{error.message}</Aviso>}
        <Campo label={tr("Usuario", "Username")} value={nombre} onChange={setNombre} autoComplete="username" autoCapitalize="none" spellCheck={false} required />
        <Campo label={tr("Contraseña", "Password")} type="password" value={clave} onChange={setClave} autoComplete="current-password" required />
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? tr("Entrando…", "Signing in…") : tr("Entrar", "Sign in")}
        </Button>
      </form>
      <p className="mt-6 text-interfaz">
        {tr("¿No tienes cuenta?", "No account yet?")}{" "}
        <Link href={`/crear-cuenta${consulta}`} className={enlace}>
          {tr("Crear cuenta", "Create account")}
        </Link>
      </p>
    </div>
  );
}

const VACIA = { nombre_usuario: "", correo: "", clave: "", clave_repetida: "" };

export function CrearCuenta() {
  const consulta = useVolver();
  const [d, setD] = useState(VACIA);
  const { busy, error, enviar } = useEnvio(() => setD(VACIA));
  const m = mensajes(error, Object.keys(d));
  const poner = (campo: keyof typeof d) => (valor: string) => setD((x) => ({ ...x, [campo]: valor }));

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const datos = { ...d, nombre_usuario: d.nombre_usuario.trim() };
    enviar(async () => {
      await post("/api/usuarios/auth/registro", datos);
      return entrar(datos.nombre_usuario, datos.clave);
    });
  }
  return (
    <div className="mx-auto max-w-md pb-12">
      <PageTitle title={tr("Crear cuenta", "Create account")} />
      <form onSubmit={onSubmit} className="space-y-4">
        {m.general && <Aviso>{m.general}</Aviso>}
        <Campo
          label={tr("Usuario", "Username")}
          hint={tr("De 3 a 30 letras sin tilde, números, puntos o guiones.", "3 to 30 unaccented letters, numbers, dots or hyphens.")}
          error={m.de("nombre_usuario")}
          value={d.nombre_usuario}
          onChange={poner("nombre_usuario")}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          required
        />
        <Campo label={tr("Correo", "Email")} type="email" error={m.de("correo")} value={d.correo} onChange={poner("correo")} autoComplete="email" required />
        <Campo label={tr("Contraseña", "Password")} type="password" hint={AYUDA_CLAVE()} error={m.de("clave")} value={d.clave} onChange={poner("clave")} autoComplete="new-password" required />
        <Campo label={tr("Repite la contraseña", "Repeat the password")} type="password" error={m.de("clave_repetida")} value={d.clave_repetida} onChange={poner("clave_repetida")} autoComplete="new-password" required />
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? tr("Creando…", "Creating…") : tr("Crear cuenta", "Create account")}
        </Button>
      </form>
      <p className="mt-6 text-interfaz">
        {tr("¿Ya tienes cuenta?", "Already have an account?")}{" "}
        <Link href={`/entrar${consulta}`} className={enlace}>
          {tr("Entrar", "Sign in")}
        </Link>
      </p>
    </div>
  );
}
