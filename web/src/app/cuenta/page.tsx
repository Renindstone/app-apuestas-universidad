import type { Metadata } from "next";
import { Suspense } from "react";
import { MiCuenta } from "@/components/cuenta/MiCuenta";
import { Loading } from "@/components/ui";

export const metadata: Metadata = { title: "Mi cuenta" };

export default function Page() {
  return (
    <Suspense fallback={<Loading lines={4} />}>
      <MiCuenta />
    </Suspense>
  );
}
