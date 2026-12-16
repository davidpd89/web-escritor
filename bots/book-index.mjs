// Lector del índice de libros de los bots (recomendaciones/bot-books.json + trozos). Lo escribe scripts/build-bot-index.py.
// El índice solo guarda lo que no se puede derivar; aquí se reconstruye la forma que usa bots/book-finder.mjs.
// Sin dependencias: funciona igual en Node y en un Cloudflare Worker.

const AFILIADO = 'davidporto-21';

/** Convierte el manifiesto y sus trozos ya leídos en `{ categorias, libros }` listo para `buscar`. */
export function expandirIndice(manifiesto, trozos) {
  if (manifiesto?.schema_version !== 2) throw new Error(`índice de bots con versión desconocida: ${manifiesto?.schema_version}`);
  const ids = Object.keys(manifiesto.categorias); // el builder los guarda ordenados y los libros apuntan a su posición
  const web = manifiesto.web, bases = manifiesto.portada_bases;
  const libros = [];
  for (const trozo of trozos) {
    for (const r of trozo.libros) {
      const formatos = {};
      for (const [f, [precio, destino]] of Object.entries(r.p || {})) {
        formatos[f] = { precio, url: destino.startsWith('http') ? destino : `https://www.amazon.es/dp/${destino}?tag=${AFILIADO}&linkCode=ogi&th=1&psc=1` };
      }
      let portada = null;
      if (r.o != null) {
        const [i, nombre] = typeof r.o === 'number' ? [r.o, `${r.i}.webp`] : [parseInt(r.o, 10), r.o.slice(r.o.indexOf(':') + 1)];
        portada = `${bases[i]}/${nombre}`;
      }
      libros.push({
        id: r.i,
        titulo: r.t,
        autores: r.a,
        sinopsis: r.s,
        categorias: r.c.map(i => ids[i]),
        edad_min: r.e ?? null,
        fecha: r.f ?? null,
        formatos,
        amazon: r.x ?? `https://www.amazon.es/s?k=${r.i.replace(/^isbn-/, '')}&tag=${AFILIADO}`,
        // La ficha publicada; /lecturas/ es una fixture que no se publica (404, #2352).
        web: r.u ? `${web}/recomendaciones/libros/${r.u}/` : `${web}/recomendaciones/`,
        portada,
      });
    }
  }
  return { categorias: manifiesto.categorias, libros };
}

/** Descarga el manifiesto y todos sus trozos (con la versión en la URL: nunca mezcla dos despliegues). */
export async function descargarIndice(url, fetcher = fetch) {
  const pedir = async u => {
    const r = await fetcher(u, { cf: { cacheTtl: 600 } });
    if (!r.ok) throw new Error(`índice ${r.status} en ${u}`);
    return r.json();
  };
  const manifiesto = await pedir(url);
  const origen = new URL(url);
  const trozos = await Promise.all(manifiesto.trozos.map(t => pedir(`${origen.origin}${t.ruta}?v=${manifiesto.version}`)));
  const total = trozos.reduce((n, t) => n + t.libros.length, 0);
  if (total !== manifiesto.total) throw new Error(`índice incompleto: ${total} de ${manifiesto.total} libros`);
  return expandirIndice(manifiesto, trozos);
}
