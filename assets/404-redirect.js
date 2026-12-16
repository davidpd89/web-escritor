// Enlaces mal formados (p. ej. "/davidportodiaz.com/cuaderno/") llegaban al 404 y
// partian las estadisticas de GoatCounter. Si la ruta lleva el dominio delante,
// reenviamos a la ruta real conservando query y hash.
// Las rutas del sitio son siempre en minusculas: "/Cuaderno/" o "/LIBROS/" (escritas a mano o autocorregidas
// por un teclado) acaban aqui con un 404; las reenviamos a la ruta en minusculas (una sola vez, sin bucle).
(function () {
  var m = location.pathname.match(/^\/(?:www\.)?(?:davidportodiaz\.com|david-porto-preview\.[a-z0-9.-]*workers\.dev)(\/.*)?$/i);
  if (m) {
    location.replace((m[1] || "/") + location.search + location.hash);
    return;
  }
  var minusculas = location.pathname.toLowerCase();
  if (minusculas !== location.pathname) location.replace(minusculas + location.search + location.hash);
})();
