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
  // También bajo /recomendaciones/ ("/recomendaciones/novedades/", QA web entera 24/12), pero solo si el destino es
  // otra ruta: "/recomendaciones/generos/no-existe/" ya es su propio destino y se queda en 404 (sin bucle).
  var a = location.pathname.match(/^\/(?:recomendaciones\/)?([a-z]+)(?:\/(.*))?$/);
  if (a && Object.prototype.hasOwnProperty.call(ATAJOS, a[1])) {
    var atajo = "/" + ATAJOS[a[1]] + (a[2] || "");
    if (atajo.replace(/\/+$/, "") !== location.pathname.replace(/\/+$/, "")) {
      location.replace(aqui(atajo) + location.search + location.hash);
      return;
    }
  }
  // "/recomendaciones/infantil/" (hallazgo FUN-05 de Copilot QA): el género vive en /recomendaciones/generos/infantil/.
  // Solo si esa página existe; si no, se queda el 404 (sin saltar a otro 404).
  // Nombres aproximados ("/recomendaciones/thriller/", "romantica", "novela-negra", 23/12): se busca en la lista de
  // géneros publicada un único género cuyo nombre contenga la palabra o la raíz (5+ letras); con dudas, 404.
  var SINONIMOS = { "novela-negra": "misterio-y-thriller", policiaca: "misterio-y-thriller", policiaco: "misterio-y-thriller",
    misterio: "misterio-y-thriller", suspense: "misterio-y-thriller", romantica: "romance", "novela-romantica": "romance",
    comic: "comic-y-novela-grafica", comics: "comic-y-novela-grafica", manga: "comic-y-novela-grafica",
    juvenil: "narrativa-juvenil", biografias: "biografias-y-memorias",
    autoayuda: "desarrollo-personal", empresa: "economia-y-empresa", recetas: "cocina" };
  function sinTilde(s) { return s.normalize ? s.normalize("NFD").replace(/[\u0300-\u036f]/g, "") : s; }
  function candidato(term, slugs) {
    if (SINONIMOS[term] && slugs.indexOf(SINONIMOS[term]) >= 0) return SINONIMOS[term];
    var partes = term.split("-").filter(function (p) { return p.length >= 4; });
    var hallados = slugs.filter(function (s) {
      var trozos = s.split("-");
      return partes.length && partes.every(function (p) {
        return trozos.some(function (t) { return t === p || (p.length >= 5 && t.length >= 5 && t.slice(0, 5) === p.slice(0, 5)); });
      });
    });
    return hallados.length === 1 ? hallados[0] : null;
  }
  var g = location.pathname.match(/^\/recomendaciones\/([a-z0-9-]+)\/?$/);
  if (g && typeof fetch === "function") {
    var term = sinTilde(decodeURIComponent(g[1]));
    var genero = aqui("recomendaciones/generos/" + term + "/");
    fetch(genero, { method: "HEAD" }).then(function (r) {
      if (r.ok) return location.replace(genero + location.search + location.hash);
      return fetch(aqui("recomendaciones/generos/")).then(function (l) { return l.ok ? l.text() : ""; }).then(function (html) {
        var slugs = [], re = /href="\/recomendaciones\/generos\/([a-z0-9-]+)\/"/g, x;
        while ((x = re.exec(html))) if (slugs.indexOf(x[1]) < 0) slugs.push(x[1]);
        var c = candidato(term, slugs);
        if (c) location.replace(aqui("recomendaciones/generos/" + c + "/") + location.search + location.hash);
      });
    }).catch(function () {});
  }
})();
