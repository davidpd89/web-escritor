import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const codigo = fs.readFileSync(new URL("../assets/404-redirect.js", import.meta.url), "utf8");

// Ejecuta el script como lo haría el navegador en la 404 y devuelve a dónde reenvía (null = se queda).
async function ejecutar(pathname, { existentes = [], search = "", hash = "" } = {}) {
  const pedidas = [];
  let destino = null;
  const location = { origin: "https://davidportodiaz.com", pathname, search, hash, replace: u => { destino = u; } };
  const fetch = async (u, opts) => { pedidas.push([u, opts.method]); return { ok: existentes.includes(u) }; };
  vm.runInNewContext(codigo, { location, fetch, URL });
  await new Promise(r => setTimeout(r, 0));
  return { destino, pedidas };
}

// Mayúsculas → su versión en minúsculas si existe, conservando query y hash.
let r = await ejecutar("/Recomendaciones/Autores/", { existentes: ["/recomendaciones/autores/"], search: "?a=1", hash: "#x" });
assert.equal(r.destino, "/recomendaciones/autores/?a=1#x");
assert.deepEqual(r.pedidas, [["/recomendaciones/autores/", "HEAD"]]);
// Si la minúscula tampoco existe, se queda en la 404 (sin bucle).
assert.equal((await ejecutar("/Nada/Aqui/", { existentes: [] })).destino, null);
// Ruta ya en minúsculas: ni pregunta.
r = await ejecutar("/no-existe/");
assert.equal(r.destino, null);
assert.deepEqual(r.pedidas, []);
// Dominio delante (comportamiento anterior intacto, también con mayúsculas en el dominio).
assert.equal((await ejecutar("/davidportodiaz.com/cuaderno/", { search: "?q=1" })).destino, "/cuaderno/?q=1");
assert.equal((await ejecutar("/www.DavidPortoDiaz.com")).destino, "/");
// Nunca sale del origen: ni protocolo-relativo ni con dominio ajeno detrás.
for (const p of ["//Evil.com/x", "/davidportodiaz.com//evil.com/", "/davidportodiaz.com///evil.com/"]) {
  r = await ejecutar(p, { existentes: ["//evil.com/x"] });
  assert.equal(r.destino, null, p);
  assert.deepEqual(r.pedidas, [], p);
}
console.log("test-404-redirect: PASS");
