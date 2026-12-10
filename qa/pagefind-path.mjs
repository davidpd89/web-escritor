// Pagefind indexa el fichero (/premios.html) y el registro usa la URL limpia (/premios): son la misma página.
// Se compara siempre la ruta canónica: sin /index.html, sin .html y sin barra final.
export function canonicalPath(p){
  const s=String(p).replace(/\/index\.html$/,'/').replace(/\.html$/,'');
  return s.length>1?s.replace(/\/$/,''):'/';
}
