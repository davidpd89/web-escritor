import assert from "node:assert/strict";
import fs from "node:fs";
import { buscar, interpretar, formatear } from "../bots/book-finder.mjs";
import { descargarIndice, expandirIndice } from "../bots/book-index.mjs";
import { manifiesto, trozos } from "./fixtures/bot-index-fixture.mjs";

// Las expectativas de búsqueda («neil gaiman» → Coraline) son del fixture, no del catálogo real, que crece cada noche.
const indice = expandirIndice(manifiesto, trozos);
const hoy = new Date("2026-11-02");
const titulos = (q, o = {}) => buscar(indice, q, { hoy, ...o }).resultados.map(r => r.libro);

// Reconstrucción de lo que el índice no guarda.
const coraline = indice.libros[0];
assert.equal(coraline.web, "https://davidportodiaz.com/recomendaciones/libros/coraline/");
assert.equal(coraline.formatos.ebook.url, "https://www.amazon.es/dp/B0H1X9ZQT8?tag=davidporto-21&linkCode=ogi&th=1&psc=1");
assert.equal(coraline.portada, "https://almacen.example/portadas/coraline-9788498382372.webp", "portada con nombre propio");
assert.equal(coraline.amazon, "https://www.amazon.es/dp/8498382378?tag=davidporto-21", "enlace propio se conserva");
assert.equal(indice.libros[1].amazon, "https://www.amazon.es/s?k=9780000000002&tag=davidporto-21", "búsqueda por ISBN derivada del id");
assert.equal(indice.libros[1].portada, "https://almacen.example/portadas/isbn-9780000000002.webp", "portada = id.webp");
assert.equal(indice.libros[4].formatos["tapa-blanda"].url, "https://www.amazon.es/dp/8425375099?tag=davidporto-21&linkCode=osi&th=1&psc=1", "URL no estándar se guarda entera");
assert.deepEqual(coraline.categorias, ["fantasia", "infantil", "terror"]);
assert.equal(coraline.edad_min, 9);
assert.equal(indice.libros[1].edad_min, null);
assert.throws(() => expandirIndice({ ...manifiesto, schema_version: 1 }, trozos), /versión desconocida/);

// Descarga: manifiesto + trozos con la versión en la URL; un trozo que falta o viene a medias no pasa por bueno.
const pedidas = [];
const servir = (trozosServidos) => async (url) => {
  pedidas.push(String(url));
  const u = new URL(url);
  if (u.pathname === "/recomendaciones/bot-books.json") return new Response(JSON.stringify(manifiesto));
  const k = trozosServidos[Number(u.pathname.match(/(\d+)\.json$/)?.[1])];
  return k ? new Response(JSON.stringify(k)) : new Response("no", { status: 404 });
};
const bajado = await descargarIndice("https://davidportodiaz.com/recomendaciones/bot-books.json", servir(trozos));
assert.equal(bajado.libros.length, 10);
assert.ok(pedidas.filter(u => u.includes("/bot-books/")).every(u => u.endsWith("?v=abc123")), "trozos pedidos con la versión del manifiesto");
await assert.rejects(descargarIndice("https://davidportodiaz.com/recomendaciones/bot-books.json", servir([trozos[0]])), /índice 404/);
await assert.rejects(descargarIndice("https://davidportodiaz.com/recomendaciones/bot-books.json", servir([trozos[0], { libros: trozos[1].libros.slice(1) }])), /incompleto: 9 de 10/);

// Interpretación de la frase.
const q1 = interpretar("Busco una novela de ciencia ficción en Kindle de menos de 9,99 €");
assert.deepEqual(q1.categorias, ["ciencia-ficcion"], "«ciencia ficción» no debe activar también divulgación");
assert.equal(q1.formato, "ebook");
assert.equal(q1.precioMax, 999);
assert.equal(interpretar("para mi hija de 9 años").edad, 9);
assert.ok(interpretar("novedades de fantasía").nuevo);
assert.deepEqual(interpretar("neil gaiman").libres, ["neil", "gaiman"]);

// Filtros duros: género, formato, precio y edad.
for (const b of titulos("thriller", { limite: 50 })) assert.ok(b.categorias.includes("misterio-y-thriller"), b.titulo);
assert.equal(titulos("thriller", { limite: 50 }).length, 4);
for (const b of titulos("fantasía en ebook", { limite: 50 })) assert.ok(b.formatos.ebook, b.titulo);
const baratas = buscar(indice, "romántica de menos de 10 euros", { hoy, limite: 50 }).resultados;
assert.deepEqual(baratas.map(r => r.libro.titulo), ["Un verano contigo"]);
for (const r of baratas) assert.ok(r.compra.precio <= 1000, r.libro.titulo);
const ninos = titulos("terror para un niño de 10 años", { limite: 50 });
assert.deepEqual(ninos.map(b => b.titulo).sort(), ["Coraline", "El monstruo del armario"]);
for (const b of ninos) {
  assert.ok(b.categorias.includes("terror"), `${b.titulo}: «terror» es obligatorio aunque también pida infantil`);
  assert.ok(b.edad_min != null && b.edad_min <= 10, b.titulo);
}

// Autor y temas.
assert.deepEqual(titulos("neil gaiman").map(b => b.titulo), ["Coraline"], "autor por palabra exacta (Neill ≠ Neil)");
assert.equal(titulos("un libro que trate de dragones")[0].titulo.includes("dragones"), true);
assert.equal(titulos("qwerty zzz").length, 0);

// Variedad: el top 3 no repite autor si hay alternativas.
const autores = titulos("thriller").map(b => b.autores[0]);
assert.equal(new Set(autores).size, autores.length, `autores repetidos: ${autores}`);

// Novedades: lo publicado va delante; lo que aún no ha salido no se llama novedad y dice su fecha (#1947).
const base = indice.libros.find(b => b.categorias.includes("fantasia"));
const conFechas = { ...indice, libros: [
  { ...base, id: "futuro", titulo: "Aún no", autores: ["Autora Una"], fecha: "2027-01-10" },
  { ...base, id: "salido", titulo: "Ya está", autores: ["Autora Dos"], fecha: "2026-12-01" },
] };
const nov = buscar(conFechas, "novedades de fantasía", { hoy: new Date("2026-12-30"), limite: 5 }).resultados;
assert.deepEqual(nov.map(r => r.libro.titulo), ["Ya está", "Aún no"]);
assert.ok(nov[0].razones.includes("novedad"));
assert.ok(!nov[1].razones.includes("novedad") && nov[1].razones.includes("en preventa, sale el 10/01/2027"));

// Respuesta formateada.
const txt = formatear(buscar(indice, "neil gaiman", { hoy }), "neil gaiman");
assert.match(txt, /\*\*1\. Coraline\*\*/);
assert.match(txt, /tag=davidporto-21/);
assert.match(txt, /Enlaces de afiliado/);
assert.match(formatear({ resultados: [], total: 0 }, "zzz"), /No he encontrado nada/);

// Índice real (lo materializa la cadena de generados; sin materializar no hay fichero y esta parte no corre).
// La cobertura frente al catálogo la garantiza `python scripts/build-bot-index.py --check`.
const raiz = new URL("../", import.meta.url);
if (fs.existsSync(new URL("recomendaciones/bot-books.json", raiz))) {
  const dePrueba = async (url) => {
    const ruta = new URL(url).pathname.replace(/^\//, "");
    return new Response(fs.readFileSync(new URL(ruta, raiz)));
  };
  const real = await descargarIndice("https://davidportodiaz.com/recomendaciones/bot-books.json", dePrueba);
  assert.ok(real.libros.length > 100, "índice vacío o incompleto: python scripts/build-bot-index.py");
  for (const b of real.libros) {
    assert.ok(b.titulo && b.web === `https://davidportodiaz.com/recomendaciones/libros/${b.web.split("/").at(-2)}/` && !b.web.includes("/lecturas/"), b.id);
    assert.match(b.amazon || "", /^https:\/\/www\.amazon\.es\//, `${b.id} sin enlace de Amazon`);
    for (const f of Object.values(b.formatos)) assert.match(f.url, /tag=davidporto-21/, `${b.id}: enlace sin tag de afiliado`);
    for (const c of b.categorias) assert.ok(real.categorias[c], `${b.id}: categoría ${c} sin nombre`);
  }
  const t0 = Date.now();
  assert.ok(buscar(real, "thriller", { hoy }).resultados.length > 0);
  assert.ok(Date.now() - t0 < 2000, `una búsqueda sobre ${real.libros.length} libros tardó ${Date.now() - t0} ms`);
}

console.log("test-book-finder: PASS");

// /lecturas/ es una fixture con noindex que no se publica: ningún texto del bot puede enviar allí (da 404).
assert.ok(!formatear(buscar(indice, "xyzzy-no-existe", { hoy }), "xyzzy").includes("/lecturas/"));
assert.ok(!formatear(buscar(indice, "novela", { hoy, limite: 1 }), "novela").includes("/lecturas/"));
