// Preguntas de lector al Asistente (25/12/2026): deben acabar en el catálogo filtrado, no en Obras ni en «no encuentro nada».
import assert from "node:assert/strict";
import { isSafeInternalPath } from "../assets/assistant-core.mjs";
import { resolveReaderQuery } from "../assets/assistant-local-knowledge.mjs";

const url = (query) => resolveReaderQuery(query)?.links[0].url;
const cases = [
  ["¿Qué libros salen esta semana?", "/recomendaciones/novedades-de-la-semana/"],
  ["¿En qué orden leo La asistenta?", "/recomendaciones/#q=La+asistenta"],
  ["orden de lectura de la saga Bevilacqua y Chamorro", "/recomendaciones/#q=Bevilacqua+y+Chamorro"],
  ["algo parecido a Harry Potter", "/recomendaciones/#q=Harry+Potter"],
  ["novela negra nórdica en audiolibro", "/recomendaciones/#grande=novela&tipo=misterio-y-thriller&formato=audiolibro"],
  ["libros para una niña de 8 años", "/recomendaciones/#grande=infantil-y-juvenil&tipo=edad-6-8"],
  ["manga para adolescentes", "/recomendaciones/#grande=infantil-y-juvenil&tipo=edad-juvenil&q=manga"],
  ["un libro barato para regalar, menos de 15 euros", "/recomendaciones/#precio_max=15"],
  ["Busco una novela histórica ambientada en Roma", "/recomendaciones/#grande=novela&tipo=historica"],
  ["los libros más vendidos en Kindle", "/recomendaciones/#formato=ebook&orden=ventas"],
  ["próximos lanzamientos de fantasía", "/recomendaciones/#grande=novela&tipo=fantasia&estado=proximos"],
  ["Busco lecturas parecidas a la fantasía juvenil", "/recomendaciones/#grande=infantil-y-juvenil&tipo=edad-juvenil&q=fantasía"],
  ["algo parecido a la novela negra", "/recomendaciones/#grande=novela&tipo=misterio-y-thriller"],
  ["novelas de misterio para niños de 10 años", "/recomendaciones/#grande=infantil-y-juvenil&tipo=edad-9-12&q=misterio"],
  ["en qué orden se leen los libros de Geronimo Stilton", "/recomendaciones/#q=Geronimo+Stilton"],
  ["libros parecidos a los de Stephen King", "/recomendaciones/#q=Stephen+King"],
  ["quiero algo de terror", "/recomendaciones/#grande=novela&tipo=terror"],
  ["recomiéndame un thriller", "/recomendaciones/#grande=novela&tipo=misterio-y-thriller"],
  ["¿Qué sale hoy?", "/recomendaciones/novedades-de-la-semana/"],
  ["qué libros salen en enero", "/recomendaciones/#estado=proximos"],
  ["el más vendido de esta semana", "/recomendaciones/#orden=ventas"],
  ["un libro parecido a Año de sequía 100%", "/recomendaciones/#q=Año+de+sequía+100"],
];
for (const [query, expected] of cases) {
  assert.equal(url(query), expected, query);
  for (const link of resolveReaderQuery(query).links) assert.ok(isSafeInternalPath(link.url), `${query}: ${link.url}`);
}

// Se buscan fichas sueltas solo cuando la pregunta dice algo que los filtros no recogen.
for (const [query, searched] of [["¿Tienes libros recomendados de fantasía?", false], ["libros para una niña de 8 años", false],
  ["los libros más vendidos en Kindle", false], ["Busco una novela histórica ambientada en Roma", true], ["libros para un niño de 6 años sobre dinosaurios", true]]) {
  assert.equal(Boolean(resolveReaderQuery(query).search), searched, query);
}

// Lo que ya tenía su respuesta (obras de David, escritores, contacto) sigue por su camino.
for (const query of [
  "¿Qué libros ha publicado David Porto Díaz?", "¿De qué trata Las manecillas del recuerdo?", "Samuel entre mundos en Kindle",
  "¿Dónde puedo leer un fragmento gratis?", "¿Qué herramientas gratuitas hay para escritores?", "Quiero publicar una novela histórica",
  "¿Qué me recomiendas leer?", "Dame lecturas de portal fantasy", "Quiero leer fantasía con magia que exige un precio real",
  "concursos de novela negra", "¿Qué tiempo hace en Bilbao?", "Hola", "Llévame a los libros", "libros de Stephen King", "",
]) assert.equal(resolveReaderQuery(query), null, query);

console.log("assistant-reader-queries: OK");
