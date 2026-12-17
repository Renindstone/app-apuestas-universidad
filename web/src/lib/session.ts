"use client";

import { useSyncExternalStore } from "react";

export type Rol = "ADMIN" | "APOSTADOR";
export interface Session {
  token: string;
  usuario: { id: number; nombre_usuario: string; rol: Rol };
}

// sessionStorage: la sesión se olvida al cerrar la pestaña
const KEY = "apuestas.sesion";
const listeners = new Set<() => void>();
let raw: string | null = null;
let current: Session | null = null;

function read(): string | null {
  try {
    return window.sessionStorage.getItem(KEY);
  } catch {
    return raw; // sin almacenamiento (modo privado): dura lo que la página abierta
  }
}

function store(value: string | null) {
  raw = value;
  current = value ? (JSON.parse(value) as Session) : null;
  try {
    if (value) window.sessionStorage.setItem(KEY, value);
    else window.sessionStorage.removeItem(KEY);
  } catch {
    // Se queda en memoria
  }
  listeners.forEach((l) => l());
}

export function getSession(): Session | null {
  const now = read();
  // Mismo texto, mismo objeto: useSyncExternalStore lo necesita para no repintar sin parar
  if (now !== raw) {
    raw = now;
    try {
      current = now ? (JSON.parse(now) as Session) : null;
    } catch {
      current = null;
    }
  }
  return current;
}

export const saveSession = (s: Session) => store(JSON.stringify(s));
export const clearSession = () => store(null);

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** La sesión; null si no hay, undefined mientras la página aún no llegó al navegador */
export function useSession(): Session | null | undefined {
  return useSyncExternalStore<Session | null | undefined>(subscribe, getSession, () => undefined);
}

/** Adónde volver tras entrar. Solo páginas de este panel. Lo decide el navegador, no un texto: él ignora tabuladores y
 * saltos de línea, y `/<tab>/otro-sitio` acaba fuera. */
export function safeReturn(path: string | null): string {
  const base = "http://panel";
  if (!path?.startsWith("/") || !URL.canParse(path, base)) return "/";
  const u = new URL(path, base);
  // Un camino que empieza por «//» volvería a leerse como otro sitio
  if (u.origin !== base || u.pathname.startsWith("//") || ["/entrar", "/crear-cuenta"].includes(u.pathname)) return "/";
  return u.pathname + u.search;
}
