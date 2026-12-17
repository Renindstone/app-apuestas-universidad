"use client";

import { type FormEvent, useId, useState } from "react";
import { Campo } from "@/components/cuenta/Campo";
import { Button } from "@/components/ui";
import { type ApiError, put } from "@/lib/api";
import { tr } from "@/lib/i18n";
import type { Perfil } from "@/lib/types";

const monedas = () => [
  ["PEN", tr("Soles (S/)", "Soles (S/)")],
  ["USD", tr("Dólares (US$)", "Dollars (US$)")],
  ["EUR", tr("Euros (€)", "Euros (€)")],
];

/** La banca la guarda ms-usuarios: este formulario es el mismo en «Mi cuenta» y en «Mis apuestas» */
export function BancaForm({ banca, moneda, onSaved, onCancel }: { banca: number; moneda: string; onSaved: (p: Perfil) => void; onCancel?: () => void }) {
  const [monto, setMonto] = useState(String(banca));
  const [divisa, setDivisa] = useState(moneda);
  const [estado, setEstado] = useState<{ busy: boolean; error?: string }>({ busy: false });
  const id = useId();

  async function guardar(e: FormEvent) {
    e.preventDefault();
    const valor = monto.trim() === "" ? NaN : Number(monto.replace(",", "."));
    if (!Number.isFinite(valor) || valor < 0) {
      setEstado({ busy: false, error: tr("Escribe un monto de 0 o más.", "Type an amount of 0 or more.") });
      return;
    }
    setEstado({ busy: true });
    try {
      const perfil = await put<Perfil>("/api/usuarios/me/banca", { banca: valor, moneda: divisa });
      setEstado({ busy: false });
      onSaved(perfil);
    } catch (err) {
      setEstado({ busy: false, error: (err as ApiError).message });
    }
  }

  return (
    <form onSubmit={guardar} className="max-w-md space-y-4" aria-label={tr("Editar banca inicial", "Edit starting bankroll")}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <Campo label={tr("Banca inicial", "Starting bankroll")} inputMode="decimal" autoComplete="off" value={monto} onChange={setMonto} error={estado.error} />
        </div>
        <div>
          <label htmlFor={id} className="mb-1 block text-nota font-semibold">
            {tr("Moneda", "Currency")}
          </label>
          <select id={id} value={divisa} onChange={(e) => setDivisa(e.target.value)} className="h-11 border border-regla bg-hoja px-2 text-tinta focus:border-boli">
            {monedas().map(([codigo, nombre]) => (
              <option key={codigo} value={codigo}>
                {nombre}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={estado.busy}>
          {estado.busy ? tr("Guardando…", "Saving…") : tr("Guardar banca", "Save bankroll")}
        </Button>
        {onCancel && (
          <Button onClick={onCancel} disabled={estado.busy}>
            {tr("Cancelar", "Cancel")}
          </Button>
        )}
      </div>
    </form>
  );
}
