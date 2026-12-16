"use client";

import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";
import { Empty, Loading, PageTitle } from "@/components/ui";
import { tr } from "@/lib/i18n";
import { useSession } from "@/lib/session";

const PUBLICAS = ["/entrar", "/crear-cuenta"];
const SOLO_ADMIN = ["/datos", "/usuarios"];

/** Sin sesión, cualquier página lleva a entrar y después vuelve. Es comodidad: quien protege los datos es el gateway. */
export function ConSesion({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const session = useSession();
  const publica = PUBLICAS.includes(path);

  useEffect(() => {
    if (session === null && !publica) {
      const aqui = window.location.pathname + window.location.search;
      router.replace(aqui === "/" ? "/entrar" : `/entrar?volver=${encodeURIComponent(aqui)}`);
    }
  }, [session, publica, router]);

  if (publica) return children;
  if (!session) return <Loading lines={5} />;
  if (session.usuario.rol !== "ADMIN" && SOLO_ADMIN.some((p) => path === p || path.startsWith(`${p}/`))) {
    return (
      <>
        <PageTitle title={tr("No tienes permiso", "No permission")} />
        <Empty>{tr("Esta página es solo para el administrador.", "This page is for the administrator only.")}</Empty>
      </>
    );
  }
  return children;
}
