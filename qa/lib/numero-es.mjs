// Lee el primer número entero de un texto de la web, que escribe los miles con punto («1.787 libros», «5.353»).
// `Number(texto.match(/^(\d+)/)[1])` leía 1 y `parseInt('1.787')` también: el contador de la web agrupa los miles.
export function enteroEs(texto) {
  const m = /^\s*(\d{1,3}(?:\.\d{3})+|\d+)(?!\d)/.exec(String(texto ?? ''));
  if (!m) throw new Error(`no empieza por un número: ${JSON.stringify(String(texto ?? '').slice(0, 40))}`);
  return Number(m[1].replaceAll('.', ''));
}

// Precio roto en una caja de formatos: NaN/undefined/null o un importe de 0,00 €. «30,00 €» NO lo es: la regla
// `/0,00\s?€/` sin límite de número lo daba por inválido (recorrido móvil 25/12, aviso alta falso).
export function precioInvalido(texto) {
  return /NaN|undefined|null|(?<![\d.])0,00\s?€/.test(String(texto ?? ''));
}
