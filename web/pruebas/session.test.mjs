// npm test: con las pruebas que trae Node, sin instalar nada
import assert from "node:assert/strict";
import { test } from "node:test";
import { safeReturn } from "../src/lib/session.ts";

test("vuelve a la misma página, con su consulta", () => {
  assert.equal(safeReturn("/partidos/12?casa=betano&x=a%20b"), "/partidos/12?casa=betano&x=a%20b");
});

test("nunca lleva fuera del panel", () => {
  for (const malo of ["//malo.pe", "/\\malo.pe", "/\t/malo.pe", "/\n/malo.pe", "\t//malo.pe", "https://malo.pe", "javascript:alert(1)", "/a/..//malo.pe", "malo", "", null])
    assert.equal(safeReturn(malo), "/", JSON.stringify(malo));
});

test("no vuelve a las páginas de entrar", () => {
  for (const p of ["/entrar", "/crear-cuenta?volver=/", "/x/../entrar"]) assert.equal(safeReturn(p), "/");
});
