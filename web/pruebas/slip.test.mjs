import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";

// «@/lib/x» es src/lib/x.ts, como en el panel
registerHooks({
  resolve: (id, ctx, next) => next(id.startsWith("@/") ? new URL(`../src/${id.slice(2)}.ts`, import.meta.url).href : id, ctx),
});
const almacen = () => {
  const m = new Map();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) };
};
globalThis.window = { localStorage: almacen(), sessionStorage: almacen() };
const { clearSession, saveSession } = await import("../src/lib/session.ts");
const { addLeg, getSlip } = await import("../src/lib/slip.ts");
const entrar = (id) => saveSession({ token: "t", usuario: { id, nombre_usuario: `u${id}`, rol: "APOSTADOR" } });

test("cada cuenta tiene su cupón", () => {
  entrar(1);
  addLeg({ matchId: "9", odds: 2 });
  clearSession();
  entrar(2);
  assert.equal(getSlip().legs.length, 0);
  clearSession();
  entrar(1);
  assert.equal(getSlip().legs.length, 1);
});
