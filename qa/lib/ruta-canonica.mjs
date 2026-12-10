// Ruta canónica de una URL pública: sin «.html», sin «/index» y sin barra final (salvo la raíz).
// El registro publica /premios y el índice de Pagefind puede devolver /premios.html (o al revés):
// son la misma página y comparar cadenas crudas rompía la auditoría nocturna (10/12).
export function rutaCanonica(url, origen = 'https://example.invalid') {
  let p = new URL(url, origen).pathname;
  p = p.replace(/\/index\.html$/, '/').replace(/\.html$/, '');
  if (p.length > 1) p = p.replace(/\/+$/, '');
  return p || '/';
}

export function mismaRuta(a, b, origen) {
  return rutaCanonica(a, origen) === rutaCanonica(b, origen);
}
