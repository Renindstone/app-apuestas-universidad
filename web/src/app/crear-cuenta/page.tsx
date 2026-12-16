import type { Metadata } from "next";
import { Suspense } from "react";
import { CrearCuenta } from "@/components/cuenta/Entrar";
import { Loading } from "@/components/ui";

export const metadata: Metadata = { title: "Crear cuenta" };

export default function Page() {
  return (
    <Suspense fallback={<Loading lines={4} />}>
      <CrearCuenta />
    </Suspense>
  );
}
