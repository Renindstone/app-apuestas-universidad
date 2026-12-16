"use client";

import useSWR, { type SWRConfiguration } from "swr";
import { lang, tr } from "./i18n";
import { clearSession, getSession, useSession } from "./session";

// El panel solo habla con el gateway. Las rutas sueltas («/matches») son del núcleo; las que empiezan por «/api/», de otro servicio
export const DIRECT_API_URL = "http://localhost:8080/api/futbol";

/** Dirección del núcleo en el gateway: la de NEXT_PUBLIC_API_URL si se configura, si no la de esta máquina. */
export function apiUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? DIRECT_API_URL).replace(/\/$/, "");
}

function urlOf(path: string): string {
  return path.startsWith("/api/") ? new URL(apiUrl()).origin + path : apiUrl() + path;
}

function authorize(headers: Headers) {
  const token = getSession()?.token;
  if (token) headers.set("Authorization", `Bearer ${token}`);
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public codigo?: string,
    /** El dato del formulario que está mal, si el error es de uno */
    public campo?: string,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  authorize(headers);
  // La API traduce sus textos al inglés si se le pide; siempre se dice, para no usar el idioma del navegador
  headers.set("Accept-Language", lang());
  // Los formularios con archivos (FormData) llevan su propio Content-Type con el separador
  if (typeof init?.body === "string") headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(urlOf(path), { ...init, headers });
  } catch {
    throw new ApiError(
      0,
      tr(
        "No hay conexión con el servidor. Comprueba que Docker está encendido y vuelve a intentarlo.",
        "No connection to the server. Check that Docker is running and try again.",
      ),
    );
  }
  if (!res.ok) {
    let body: { error?: string; detalle?: string; campo?: string } = {};
    try {
      body = await res.json();
    } catch {
      // Respuesta sin JSON
    }
    // Sesión vencida o cuenta desactivada: se olvida, y ConSesion lleva a entrar y luego vuelve aquí
    if (getSession() && (body.error === "NO_AUTORIZADO" || body.error === "CUENTA_DESACTIVADA")) clearSession();
    throw new ApiError(
      res.status,
      body.detalle ?? tr(`El servidor respondió con un error ${res.status}.`, `The server answered with error ${res.status}.`),
      body.error,
      body.campo,
    );
  }
  return res.json() as Promise<T>;
}

export function post<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export function put<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "PUT", body: JSON.stringify(body) });
}

export function patch<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
}

export function del<T>(path: string): Promise<T> {
  return api<T>(path, { method: "DELETE" });
}

/** Sube un formulario con archivos (multipart). */
export function upload<T>(path: string, form: FormData): Promise<T> {
  return api<T>(path, { method: "POST", body: form });
}

/** Descarga un archivo protegido por la clave y lo deja como URL local (para <img>). */
export async function blobUrl(path: string): Promise<string> {
  const headers = new Headers();
  authorize(headers);
  const res = await fetch(urlOf(path), { headers });
  if (!res.ok) throw new ApiError(res.status, tr(`No se pudo cargar la imagen (${res.status}).`, `Could not load the image (${res.status}).`));
  return URL.createObjectURL(await res.blob());
}

export function useApi<T>(path: string | null, config?: SWRConfiguration<T, ApiError>) {
  const session = useSession();
  // El idioma y la cuenta van en la clave: quien entra después en la misma pestaña no ve lo del anterior
  return useSWR<T, ApiError>(path && session ? [path, lang(), session.usuario.id] : null, ([p]: [string]) => api<T>(p), {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
    ...config,
  });
}
