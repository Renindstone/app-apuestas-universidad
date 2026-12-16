import type { Metadata } from "next";
import { Suspense } from "react";
import { Entrar } from "@/components/cuenta/Entrar";
import { Loading } from "@/components/ui";

export const metadata: Metadata = { title: "Entrar" };

export default function Page() {
  return (
    <Suspense fallback={<Loading lines={4} />}>
      <Entrar />
    </Suspense>
  );
}
