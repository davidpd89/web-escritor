// Rescata en el navegador dos clases de enlace que acaban en 404 (el alojamiento no admite reglas de redirección):
// 1) Enlaces mal formados con el dominio delante ("/davidportodiaz.com/cuaderno/") partían las estadísticas de
//    GoatCounter: reenviamos a la ruta real conservando query y hash.
// 2) Rutas con mayúsculas ("/Recomendaciones/Autores/"): todas las URL del sitio son minúsculas; si la versión en
//    minúsculas existe (HEAD 2xx) reenviamos a ella. La minúscula no vuelve a entrar aquí (no tiene mayúsculas).
// Solo se reenvía dentro del propio origen: una ruta como "//otro.com/" nunca sale del sitio (redirección abierta).
(function () {
  var loc = location;
  function interno(ruta) {
    if (ruta.charAt(0) !== "/" || ruta.charAt(1) === "/" || ruta.charAt(1) === "\\") return null;
    var u = new URL(ruta, loc.origin);
    return u.origin === loc.origin ? u.pathname : null;
  }
  var m = loc.pathname.match(/^\/(?:www\.)?(?:davidportodiaz\.com|david-porto-preview\.[a-z0-9.-]*workers\.dev)(\/.*)?$/i);
  if (m) {
    var real = interno(m[1] || "/");
    if (real) loc.replace(real + loc.search + loc.hash);
    return;
  }
  var path = loc.pathname;
  var lower = path.toLowerCase();
  if (lower === path || typeof fetch !== "function") return;
  var destino = interno(lower);
  if (!destino) return;
  fetch(destino, { method: "HEAD", credentials: "omit", redirect: "follow" }).then(function (r) {
    if (r.ok) loc.replace(destino + loc.search + loc.hash);
  }, function () {});
})();
