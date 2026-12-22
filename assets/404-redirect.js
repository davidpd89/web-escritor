// Enlaces mal formados (p. ej. "/davidportodiaz.com/cuaderno/") llegaban al 404 y
// partian las estadisticas de GoatCounter. Si la ruta lleva el dominio delante,
// reenviamos a la ruta real conservando query y hash.
// Las rutas del sitio son siempre en minusculas: "/Cuaderno/" o "/LIBROS/" (escritas a mano o autocorregidas
// por un teclado) acaban aqui con un 404; las reenviamos a la ruta en minusculas (una sola vez, sin bucle).
(function () {
  // Siempre dentro de este origen: "//otro.com" o "/\otro.com" (barras de más) no pueden ser un destino externo.
  function aqui(ruta) {
    return location.origin + "/" + ruta.replace(/^[/\\]+/, "");
  }
  var m = location.pathname.match(/^\/(?:www\.)?(?:davidportodiaz\.com|david-porto-preview\.[a-z0-9.-]*workers\.dev)(\/.*)?$/i);
  if (m) {
    location.replace(aqui(m[1] || "/") + location.search + location.hash);
    return;
  }
  var minusculas = location.pathname.toLowerCase();
  if (minusculas !== location.pathname) {
    location.replace(aqui(minusculas) + location.search + location.hash);
    return;
  }
  // Atajos que un lector escribe a mano ("/novedades/", "/generos/fantasia/") y que viven bajo /recomendaciones/.
  // Solo primer segmento sin página propia; el resto de la ruta se conserva.
  var ATAJOS = {
    novedades: "recomendaciones/novedades-de-la-semana/",
    catalogo: "recomendaciones/",
    generos: "recomendaciones/generos/",
    autores: "recomendaciones/autores/",
    audiolibros: "recomendaciones/audiolibros/"
  };
  var a = location.pathname.match(/^\/([a-z]+)(?:\/(.*))?$/);
  if (a && Object.prototype.hasOwnProperty.call(ATAJOS, a[1])) {
    location.replace(aqui(ATAJOS[a[1]] + (a[2] || "")) + location.search + location.hash);
  }
})();
