// Rotacion de fichas en la auditoria completa del reflow.
//
// Las familias de paginas que crecen con el catalogo (fichas de libro, autor y editorial, listados paginados y
// editoriales de primer nivel) salen de una misma plantilla. Recorrerlas todas, o una fraccion fija 1/K, hace que
// la duracion crezca con el catalogo: el 02/12/2026, con K=7 y 17.291 libros, cada shard tardaba 60-70 min contra
// un limite de 70. Ahora cada run recorre un PRESUPUESTO fijo de fichas (REFLOW_DETAIL_BUDGET), avanzando un cursor
// sobre el orden por hash: la duracion queda fija y lo que crece con el catalogo es el ciclo de cobertura
// (total / presupuesto runs de main). Las N mas pesadas de cada familia (peor caso de la plantilla) entran siempre.
// El resto de paginas se recorre siempre entero.
export const FAMILY_ROUTE = /^\/(?:recomendaciones\/(libros|autores|editoriales)\/[^/]+|recomendaciones\/(pagina)\/\d+|(editoriales)\/[^/]+)\/$/;
// Compatibilidad: nombre anterior.
export const DETAIL_ROUTE = FAMILY_ROUTE;
const SPACE = 2 ** 32;

export function familyOf(route) {
  const m = FAMILY_ROUTE.exec(route);
  if (!m) return null;
  if (m[1]) return m[1];
  if (m[2]) return 'paginas';
  return 'editoriales-portada';
}

// FNV-1a de 32 bits: estable entre runs, shards y versiones de Node.
export function routeHash(route) {
  let h = 0x811c9dc5;
  for (let i = 0; i < route.length; i++) {
    h ^= route.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h;
}

export function routeBucket(route, k) {
  return routeHash(route) % k;
}

// routes: todas las rutas. budget: fichas por run (0 o no entero positivo = todas). cursor: posicion en [0, 2^32)
// donde empieza este run. Devuelve las rutas a recorrer y `next`, el cursor del run siguiente: justo despues de la
// ultima ficha recorrida. Las altas caen en su posicion por hash sin mover a las demas.
export function selectFamilyRoutes(routes, { budget, cursor = 0, heaviest = 5, sizeOf = () => 0 }) {
  const keep = [];
  const families = new Map();
  for (const route of routes) {
    const fam = familyOf(route);
    if (!fam) keep.push(route);
    else (families.get(fam) || families.set(fam, []).get(fam)).push(route);
  }
  const all = [...families.values()].flat();
  const start = ((Math.trunc(Number(cursor)) % SPACE) + SPACE) % SPACE;
  const unlimited = !Number.isInteger(budget) || budget <= 0 || budget >= all.length;
  const ordered = all.map((r) => [routeHash(r), r]).sort((a, b) => a[0] - b[0] || a[1].localeCompare(b[1]));
  let chosenList = ordered;
  let next = start;
  if (!unlimited) {
    let first = ordered.findIndex(([h]) => h >= start);
    if (first < 0) first = 0;
    chosenList = Array.from({ length: budget }, (_, i) => ordered[(first + i) % ordered.length]);
    next = (chosenList[chosenList.length - 1][0] + 1) % SPACE;
  }
  const chosen = new Set(chosenList.map(([, r]) => r));
  const kinds = {};
  for (const [fam, list] of families) {
    const bySize = list.map((r) => [r, sizeOf(r)]).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    for (const [r] of bySize.slice(0, heaviest)) chosen.add(r);
    kinds[fam] = { total: list.length, audited: list.filter((r) => chosen.has(r)).length };
  }
  return {
    routes: [...keep, ...chosen].sort((a, b) => a.localeCompare(b)),
    skipped: all.length - [...chosen].length,
    kinds,
    next,
    cycleRuns: unlimited ? 1 : Math.ceil(all.length / budget),
  };
}
