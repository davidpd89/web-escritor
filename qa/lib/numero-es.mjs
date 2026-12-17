// Números con el formato es-ES del catálogo: «5.353 libros» (punto de millar), «1 libro».
// `Number.parseInt('5.353 libros')` lee 5: cualquier QA que compare un contador con un total de más de
// 999 libros tiene que pasar por aquí (#2407, 17/12: «5353 frente a 5»).

/**
 * Número entero con el que empieza `texto`, con separador de millar es-ES (punto, espacio duro o fino).
 * Devuelve NaN si no empieza por un número. «5.353 libros» → 5353.
 */
export function contadorEs(texto) {
  const m = String(texto ?? '').trimStart().match(/^(\d{1,3}(?:[.  ]\d{3})+|\d+)/);
  return m ? Number(m[1].replace(/[.  ]/g, '')) : NaN;
}
