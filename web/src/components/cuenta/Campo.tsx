"use client";

import { type InputHTMLAttributes, type ReactNode, useId } from "react";
import type { ApiError } from "@/lib/api";
import { tr } from "@/lib/i18n";

/** Campo de formulario: etiqueta visible, ayuda y el error justo debajo, enlazado para los lectores de pantalla */
export function Campo({
  label,
  hint,
  error,
  onChange,
  ...input
}: { label: string; hint?: string; error?: string | null; onChange: (value: string) => void } & Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "onChange"
>) {
  const id = useId();
  const nota = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-nota font-semibold">
        {label}
      </label>
      <input
        {...input}
        id={id}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={!!error}
        aria-describedby={nota ? `${id}-nota` : undefined}
        className={`h-11 w-full border bg-hoja px-3 text-tinta focus:border-boli ${error ? "border-rojo" : "border-regla"}`}
      />
      {nota && (
        <p id={`${id}-nota`} role={error ? "alert" : undefined} className={`mt-1 text-nota ${error ? "font-semibold text-rojo" : "text-grafito"}`}>
          {nota}
        </p>
      )}
    </div>
  );
}

/** El error de un formulario: el del campo que falló, o el general si no es de ningún campo */
export function mensajes(e: ApiError | null, campos: readonly string[]): { de: (campo: string) => string | null; general: string | null } {
  const enCampo = !!e?.campo && campos.includes(e.campo);
  return { de: (c) => (enCampo && e?.campo === c ? e.message : null), general: e && !enCampo ? e.message : null };
}

export function Aviso({ children, ok = false }: { children: ReactNode; ok?: boolean }) {
  return (
    <p role={ok ? "status" : "alert"} className={`border-t-[3px] px-4 py-3 text-interfaz font-semibold ${ok ? "border-boli bg-boli-suave/60" : "border-rojo bg-rojo-suave/60"}`}>
      {children}
    </p>
  );
}

export const AYUDA_CLAVE = () => tr("8 caracteres o más.", "8 characters or more.");
