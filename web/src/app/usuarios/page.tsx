import type { Metadata } from "next";
import { Suspense } from "react";
import { Usuarios } from "@/components/cuenta/Usuarios";
import { Loading } from "@/components/ui";

export const metadata: Metadata = { title: "Usuarios" };

export default function Page() {
  return (
    <Suspense fallback={<Loading lines={4} />}>
      <Usuarios />
    </Suspense>
  );
}
