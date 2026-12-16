import type { Me } from "@/lib/types";

// En esta versión no hay capturas ni agentes de Claude: las pantallas heredadas los esconden con la IA apagada
const ME: Me = { username: "", ai_enabled: false, can_investigate: false };

export function useMe(): { me: Me } {
  return { me: ME };
}
