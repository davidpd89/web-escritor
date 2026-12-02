// Muestra rotatoria de rutas para los recorridos que visitan todo el sitio (misma regla que scripts/pa11y_urls.py).
// Las familias generadas con una plantilla (fichas de libro, autores, editoriales) pasan de 18.000 páginas y crecen
// cada noche: recorrerlas todas dejó de caber en el límite del job (sitewide-console-errors: 40 min, cancelado desde
// el 29/11 en la auditoría nocturna). De cada familia con más de `limite` páginas entra una de cada `vueltas`,
// empezando por el turno `dia`, así que en unas semanas pasan todas; las páginas sueltas entran siempre.
export const LIMITE_FAMILIA = 100;

export function familia(ruta) {
  const partes = ruta.split('/').length - 1; // nº de barras, como `ruta.count('/')` en Python
  return partes > 2 ? ruta.replace(/[^/]+\/$/, '*/') : ruta;
}

export function elegirRutas(rutas, dia, limite = LIMITE_FAMILIA) {
  const grupos = new Map();
  for (const ruta of rutas) {
    const f = familia(ruta);
    if (!grupos.has(f)) grupos.set(f, []);
    grupos.get(f).push(ruta);
  }
  const elegidas = new Set();
  for (const miembros of grupos.values()) {
    if (miembros.length <= limite) {
      miembros.forEach((r) => elegidas.add(r));
    } else {
      const vueltas = Math.ceil(miembros.length / limite);
      for (let i = dia % vueltas; i < miembros.length; i += vueltas) elegidas.add(miembros[i]);
    }
  }
  return rutas.filter((r) => elegidas.has(r));
}

// El turno lo fija el workflow una vez por ejecución (run_number); en local, el día.
export function turnoDelDia(env = process.env) {
  const n = Number(env.SITEWIDE_DIA ?? env.GITHUB_RUN_NUMBER);
  return Number.isInteger(n) && n >= 0 ? n : Math.floor(Date.now() / 86400000);
}
