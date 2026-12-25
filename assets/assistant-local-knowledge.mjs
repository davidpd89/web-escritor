import { foldQuery } from "./assistant-core.mjs";
import { EDITORIAL_PUBLIC_FACTS } from "./editorial-public-facts.mjs";

function includesAny(text, phrases) {
  return phrases.some((phrase) => text.includes(phrase));
}

function words(text) {
  return [...new Set(String(text || "").split(/[^\p{L}\p{N}]+/u).filter(Boolean))];
}

function includesWordFrom(text, candidates) {
  const tokens = new Set(words(text));
  return candidates.some((candidate) => tokens.has(candidate));
}

function boundedEditDistance(left, right, maxDistance = 2) {
  const a = String(left || "");
  const b = String(right || "");
  if (a === b) return 0;
  if (Math.abs(a.length - b.length) > maxDistance) return maxDistance + 1;
  const previous = Array.from({ length: b.length + 1 }, (_, index) => index);
  for (let row = 1; row <= a.length; row += 1) {
    const current = [row];
    let rowMin = row;
    for (let column = 1; column <= b.length; column += 1) {
      const cost = a[row - 1] === b[column - 1] ? 0 : 1;
      const value = Math.min(
        current[column - 1] + 1,
        previous[column] + 1,
        previous[column - 1] + cost,
      );
      current[column] = value;
      rowMin = Math.min(rowMin, value);
    }
    if (rowMin > maxDistance) return maxDistance + 1;
    previous.splice(0, previous.length, ...current);
  }
  return previous[b.length];
}

function entityMatch(text, aliases) {
  const foldedAliases = aliases.map(foldQuery).filter(Boolean);
  if (includesAny(text, foldedAliases)) return true;

  const queryWords = words(text);
  return foldedAliases.some((alias) => {
    if (alias.includes(" ") || alias.length < 5) return false;
    const maxDistance = alias.length >= 8 ? 2 : 1;
    return queryWords.some((token) => token.length >= 5 && boundedEditDistance(token, alias, maxDistance) <= maxDistance);
  });
}

function result(intent, answer, sourceIds, options = {}) {
  return {
    intent,
    answer,
    sourceIds,
    confidence: options.confidence || "high",
    pending: options.pending || null,
    suggestions: options.suggestions || [],
  };
}

const STARTER_SUGGESTIONS = Object.freeze([
  { label: "Ver los libros", query: "¿Qué libros ha publicado David Porto Díaz?" },
  { label: "Leer un fragmento", query: "¿Dónde puedo leer un fragmento gratis?" },
  { label: "Herramientas", query: "¿Qué herramientas gratuitas hay para escritores?" },
]);

const SITE_SUGGESTIONS = Object.freeze([
  { label: "Obras", query: "Llévame a los libros" },
  { label: "Cuaderno", query: "Quiero ver el Cuaderno" },
  { label: "Herramientas", query: "Quiero ver las herramientas" },
]);

const MANECILLAS_ALIASES = Object.freeze([
  "manecillas",
  "las manecillas del recuerdo",
  "libro de las manecillas",
  "libro del reloj",
  "reloj del recuerdo",
]);

// Las manecillas del recuerdo is (as of 2026-09-04) the only book on the
// site with a Kindle edition, so a bare "kindle"/"ebook" mention -- even
// without the title itself -- unambiguously identifies it, as long as
// Samuel/Noveris aren't also mentioned. This lets "¿cuándo salió en
// Kindle?" resolve correctly instead of falling through unmatched.
const KINDLE_EDITION_TERMS = Object.freeze([
  "kindle",
  "ebook",
  "e-book",
  "libro electronico",
  "version digital",
  "edicion digital",
  "formato digital",
]);

const PAPER_EDITION_TERMS = Object.freeze([
  "papel",
  "tapa blanda",
  "fisico",
  "fisica",
  "impreso",
  "impresa",
  "edicion impresa",
  "version impresa",
]);

const EDITION_DIFFERENCE_TERMS = Object.freeze([
  "diferencia entre",
  "diferencias entre",
  "que diferencia hay",
  "que diferencias hay",
  "en que se diferencian",
  "en que se diferencia",
]);

const PAGE_COUNT_TERMS = Object.freeze([
  "cuantas paginas",
  "numero de paginas",
  "paginas tiene",
]);

const MANECILLAS_DATE_TERMS = Object.freeze(["cuando", "fecha", "publica", "sale", "lanzamiento"]);

const SAMUEL_ALIASES = Object.freeze([
  "samuel",
  "samuel entre mundos",
  "libro de samuel",
]);

const NOVERIS_ALIASES = Object.freeze([
  "noveris",
  "mundo de samuel",
  "universo de samuel",
]);

const RECOMMENDATION_TERMS = Object.freeze([
  "recomiend",
  "recomendacion",
  "recomendaciones",
  "recomendado",
  "recomendada",
  "que leer",
  "que puedo leer",
  "que libros",
  "lecturas",
  "libros parecidos",
  "busco libros",
  "quiero libros",
  "quiero leer",
  "dame lecturas",
]);

const PORTAL_RECOMMENDATION_TERMS = Object.freeze([
  "portal fantasy",
  "fantasia de portales",
  "cruzar a otro mundo",
]);

const MAGIC_COST_RECOMMENDATION_TERMS = Object.freeze([
  "magia con coste",
  "magia tenga un coste",
  "magia tiene un coste",
  "magia con consecuencias",
  "magia que exige un precio",
  "magia exige un precio",
  "usar magia cueste",
  "usar magia cuesta",
  "magia cueste",
  "precio real",
  "precio de la magia",
]);

const READ_TERMS = Object.freeze([
  "fragmento",
  "fragmentos",
  "capitulo",
  "muestra",
  "leer gratis",
  "primeras paginas",
  "primeras páginas",
  "probar",
  "echar un vistazo",
  "leer algo",
]);

const NAVIGATION_TERMS = Object.freeze([
  "donde esta",
  "donde encuentro",
  "como llego",
  "llevame",
  "ir a",
  "abrir",
  "enlace",
  "pagina",
  "seccion",
]);

const EDITORIAL_SUBMISSION_PHRASES = Object.freeze([
  "editorial",
  "editoriales",
  "mandar manuscrito",
  "mandar un manuscrito",
  "mandar mi manuscrito",
  "mando manuscrito",
  "mando un manuscrito",
  "enviar manuscrito",
  "enviar mi manuscrito",
  "enviar novela",
  "enviar mi novela",
  "mandar novela",
  "mandar mi novela",
  "mando novela",
  "publicar manuscrito",
  "publicar novela",
  "presentar obra",
  "presentar mi obra",
  "aceptan manuscritos",
]);

function asksEditorialSubmission(text) {
  if (includesAny(text, EDITORIAL_SUBMISSION_PHRASES)) return true;
  const hasSubmissionAction = includesWordFrom(text, ["mandar", "mando", "enviar", "envio", "publicar", "presentar", "presento"]);
  const hasManuscriptObject = includesWordFrom(text, ["manuscrito", "novela", "obra", "libro", "texto"]);
  return hasSubmissionAction && hasManuscriptObject;
}

function isGreetingOnly(text) {
  return /^(?:hola|buenas|buenos dias|buenas tardes|buenas noches|hey|ey)(?:[ ,.!¡¿?]*(?:que tal|como estas))?[ ,.!¡¿?]*$/u.test(text);
}

function isThanksOnly(text) {
  return /^(?:gracias|muchas gracias|mil gracias|genial,? gracias|perfecto,? gracias|vale,? gracias)[ ,.!¡¿?]*$/u.test(text);
}

function isFarewellOnly(text) {
  return /^(?:adios|hasta luego|hasta pronto|nos vemos|chao|ciao)[ ,.!¡¿?]*$/u.test(text);
}

export function resolveLocalAnswer(query, context = {}) {
  const q = foldQuery(query);
  if (!q) return null;

  // Small talk only wins when the whole turn is social. A prefix such as
  // "Hola, ¿de qué trata Manecillas?" must continue to the real intent.
  if (isGreetingOnly(q)) {
    return result(
      "greeting",
      "Hola. Puedes preguntarme por los libros, fragmentos, artículos, herramientas, editoriales, convocatorias, eventos o información sobre David.",
      [],
      { suggestions: STARTER_SUGGESTIONS },
    );
  }

  if (includesAny(q, ["quien eres", "que puedes hacer", "para que sirves", "como puedes ayudarme", "en que puedes ayudarme", "para que sirve esto"])) {
    return result(
      "capabilities",
      "Sirvo para encontrar contenido dentro de esta web. Puedo responder preguntas breves sobre lo publicado y, si no hay una respuesta exacta, llevarte a la página más útil.",
      [],
      { suggestions: STARTER_SUGGESTIONS },
    );
  }

  if (isThanksOnly(q)) {
    return result(
      "thanks",
      "De nada. Si quieres seguir, dime qué necesitas encontrar y te llevo a la parte adecuada de la web.",
      [],
      { suggestions: STARTER_SUGGESTIONS },
    );
  }

  if (isFarewellOnly(q)) {
    return result("farewell", "Hasta luego. Cuando vuelvas, puedes preguntarme directamente por cualquier parte de la web.", []);
  }

  const mentionsManecillas = entityMatch(q, MANECILLAS_ALIASES);
  const mentionsSamuel = entityMatch(q, SAMUEL_ALIASES);
  const mentionsNoveris = entityMatch(q, NOVERIS_ALIASES);
  const asksFragment = includesAny(q, READ_TERMS);
  const asksNavigation = includesAny(q, NAVIGATION_TERMS);
  // Pregunta por la obra premiada en sí («al otro lado», «el microrrelato»), no por
  // la lista de premios: se resuelve antes que asksAward, que también captura «ganador».
  const asksMicrostory = includesAny(q, ["al otro lado", "microrrelato ganador", "microrrelato premiado", "relato ganador", "que microrrelato", "cual es el microrrelato", "leer el microrrelato", "el microrrelato de david"]);
  const asksAward = includesAny(q, ["premio", "premios", "premiado", "reconocimiento", "reconocimientos", "finalista", "ganador", "letras como espada", "juan andres", "teno", "aullidos en papel", "aullidos"]);
  const asksBuy = includesAny(q, ["comprar", "compra", "donde compro", "kindle", "ebook", "libro electronico", "amazon", "cuanto cuesta", "precio"]);
  const asksRecommendation = includesAny(q, RECOMMENDATION_TERMS);
  const asksPortalRecommendation = asksRecommendation && (
    includesAny(q, PORTAL_RECOMMENDATION_TERMS)
    || (mentionsSamuel && includesAny(q, ["parecidos", "cruzar a otro mundo"]))
  );
  const asksMagicCostRecommendation = asksRecommendation && includesAny(q, MAGIC_COST_RECOMMENDATION_TERMS);

  if (context.pending === "fragment-choice") {
    if (mentionsSamuel || mentionsNoveris || includesAny(q, ["primer capitulo", "capitulo 1"])) {
      return result("samuel-fragment", "Sí. El primer capítulo completo de «Samuel entre mundos» está disponible para leer en la web.", ["samuel-fragment"]);
    }
    if (mentionsManecillas || includesAny(q, ["el del reloj", "el de la memoria"])) {
      return result("manecillas-fragment", "Sí. Hay una página con fragmentos de «Las manecillas del recuerdo». Puedes leerlos aquí antes de ir a la ficha del libro.", ["work-manecillas-fragments"]);
    }
  }

  if (asksFragment && mentionsManecillas) {
    return result("manecillas-fragment", "Sí. Hay una página con fragmentos de «Las manecillas del recuerdo». Puedes leerlos aquí antes de ir a la ficha del libro.", ["work-manecillas-fragments"]);
  }
  if (asksFragment && (mentionsSamuel || mentionsNoveris)) {
    return result("samuel-fragment", "Sí. El primer capítulo completo de «Samuel entre mundos» está disponible para leer en la web.", ["samuel-fragment"]);
  }
  if (asksFragment && !mentionsManecillas && !mentionsSamuel && !mentionsNoveris) {
    return result(
      "fragment-choice",
      "Sí. ¿Quieres leer «Las manecillas del recuerdo» o el primer capítulo de «Samuel entre mundos»?",
      ["work-manecillas-fragments", "samuel-fragment"],
      {
        pending: "fragment-choice",
        suggestions: [
          { label: "Las manecillas", query: "Quiero leer un fragmento de Las manecillas del recuerdo" },
          { label: "Samuel", query: "Quiero leer el primer capítulo de Samuel entre mundos" },
        ],
      },
    );
  }

  if (asksPortalRecommendation) {
    return result(
      "recommendations-portal-fantasy",
      "Si buscas portal fantasy juvenil en español, esta selección reúne diez libros recomendados y explica por qué encaja cada uno.",
      ["recommend-portal-es"],
    );
  }

  if (asksMagicCostRecommendation) {
    return result(
      "recommendations-magic-cost",
      "Si buscas fantasía donde la magia tenga un coste o consecuencias, esta selección reúne seis libros en español centrados precisamente en ese criterio.",
      ["recommend-magic-cost"],
    );
  }

  const asksKindleEdition = includesAny(q, KINDLE_EDITION_TERMS);
  const asksPaperEdition = includesAny(q, PAPER_EDITION_TERMS);
  // Bare "kindle"/"ebook" implies Manecillas (see KINDLE_EDITION_TERMS
  // above) as long as the turn isn't actually about Samuel/Noveris.
  const mentionsManecillasEffective = mentionsManecillas || (asksKindleEdition && !mentionsSamuel && !mentionsNoveris);

  if (mentionsManecillasEffective) {
    const { manecillas } = EDITORIAL_PUBLIC_FACTS;
    const kindle = manecillas.kindleEdition;
    const asksEditionDifference = includesAny(q, EDITION_DIFFERENCE_TERMS);
    const asksIsbn = includesAny(q, ["isbn"]);
    const asksAsin = includesAny(q, ["asin"]);
    const asksPageCount = includesAny(q, PAGE_COUNT_TERMS);
    const asksDate = includesAny(q, MANECILLAS_DATE_TERMS);
    const kindleOnly = asksKindleEdition && !asksPaperEdition && kindle;
    const paperOnly = asksPaperEdition && !asksKindleEdition;

    if (asksEditionDifference && kindle) {
      return result(
        "manecillas-editions",
        `«${manecillas.title}» tiene dos ediciones distintas: tapa blanda (${manecillas.publisher}, ${manecillas.publicationDateHuman}, ISBN ${manecillas.isbn}, ${manecillas.numberOfPages} páginas, ${manecillas.priceEUR.toFixed(2).replace(".", ",")} €) y Kindle (${kindle.publicationDateHuman}, ISBN-13 ${kindle.isbn13}, ASIN ${kindle.asin}, ${kindle.printLengthPages} páginas de longitud impresa, ${kindle.priceEUR.toFixed(2).replace(".", ",")} €). Ambas tienen ya una URL de compra verificada propia.`,
        ["work-manecillas-kindle", "work-manecillas"],
      );
    }

    if (asksAsin && kindle) {
      return result("manecillas-asin", `El ASIN de la edición Kindle de «${manecillas.title}» es ${kindle.asin}.`, ["work-manecillas-kindle"]);
    }

    if (asksIsbn) {
      if (kindleOnly) {
        return result("manecillas-isbn-kindle", `El ISBN-13 de la edición Kindle de «${manecillas.title}» es ${kindle.isbn13}.`, ["work-manecillas-kindle"]);
      }
      if (paperOnly) {
        return result("manecillas-isbn-paper", `El ISBN de la edición en tapa blanda de «${manecillas.title}» es ${manecillas.isbn}.`, ["work-manecillas"]);
      }
      return result(
        "manecillas-isbn",
        kindle
          ? `«${manecillas.title}» tiene dos ISBN distintos: ${manecillas.isbn} en tapa blanda y ${kindle.isbn13} (ISBN-13) en Kindle.`
          : `El ISBN de «${manecillas.title}» es ${manecillas.isbn}.`,
        ["work-manecillas", "work-manecillas-kindle"],
      );
    }

    if (asksPageCount) {
      if (kindleOnly) {
        return result("manecillas-pages-kindle", `La edición Kindle de «${manecillas.title}» indica ${kindle.printLengthPages} páginas de longitud impresa (print length), una cifra distinta de la paginación real de la tapa blanda.`, ["work-manecillas-kindle"]);
      }
      if (paperOnly || !kindle) {
        return result("manecillas-pages-paper", `La edición en tapa blanda de «${manecillas.title}» tiene ${manecillas.numberOfPages} páginas.`, ["work-manecillas"]);
      }
      return result(
        "manecillas-pages",
        `La tapa blanda de «${manecillas.title}» tiene ${manecillas.numberOfPages} páginas; la edición Kindle indica ${kindle.printLengthPages} páginas de longitud impresa, una cifra distinta propia del formato digital.`,
        ["work-manecillas", "work-manecillas-kindle"],
      );
    }

    if (asksDate) {
      if (kindleOnly) {
        return result("manecillas-date-kindle", `La edición Kindle de «${manecillas.title}» está disponible desde el ${kindle.publicationDateHuman}.`, ["work-manecillas-kindle"]);
      }
      return result("manecillas-date", `La fecha de publicación de «${manecillas.title}» es el ${manecillas.publicationDateHuman}, con ${manecillas.publisher}.`, ["work-manecillas"]);
    }

    if (asksBuy) {
      if (paperOnly) {
        return result("manecillas-buy-paper", `Sí, la edición en tapa blanda de «${manecillas.title}» ya está disponible por ${manecillas.priceEUR.toFixed(2).replace(".", ",")} €.`, ["work-manecillas"]);
      }
      const answer = kindle
        ? `Sí, «${manecillas.title}» ya está disponible en tapa blanda (${manecillas.priceEUR.toFixed(2).replace(".", ",")} €) y en Kindle (${kindle.priceEUR.toFixed(2).replace(".", ",")} €). También puedes descargar gratis una muestra del capítulo 1.1 antes de comprarlo.`
        : `«${manecillas.title}» ya está disponible por ${manecillas.priceEUR.toFixed(2).replace(".", ",")} €.`;
      return result("manecillas-buy", answer, ["work-manecillas-kindle", "work-manecillas"]);
    }

    if (asksNavigation) {
      return result("manecillas", "La página de «Las manecillas del recuerdo» reúne la información principal del libro. Puedes abrirla desde aquí.", ["work-manecillas"]);
    }
    return result("manecillas", "«Las manecillas del recuerdo» es una novela coral sobre el tiempo heredado y la memoria familiar, unida por un reloj que va pasando de mano en mano y adquiere significados distintos en cada vida.", ["work-manecillas"]);
  }

  if ((mentionsSamuel || mentionsNoveris) && asksAward) {
    const { letrasComoEspada, juanAndresTeno, aullidosEnPapel } = EDITORIAL_PUBLIC_FACTS.recognitions;
    return result(
      "samuel-awards",
      `No se atribuye a «Samuel entre mundos» el ${letrasComoEspada.result} ${letrasComoEspada.organizer} de ${letrasComoEspada.year} ni el premio de ${aullidosEnPapel.organizer} en «${aullidosEnPapel.name}»: son certámenes de microrrelatos que pertenecen a ${letrasComoEspada.holder}, no a un libro. Tampoco se atribuye al libro la selección ${juanAndresTeno.result} del ${juanAndresTeno.name}, porque la obra presentada no está identificada en la fuente pública oficial localizada.`,
      ["awards", "work-samuel"],
    );
  }
  if (mentionsNoveris) {
    return result("noveris", "Noveris es el mundo fantástico de «Samuel entre mundos». Su guía reúne el universo, las facciones, el sistema mágico y el glosario.", ["samuel-noveris"]);
  }
  if (mentionsSamuel) {
    if (asksNavigation) {
      return result("samuel", "La página de «Samuel entre mundos» reúne la información principal del libro y sus materiales relacionados. Puedes abrirla desde aquí.", ["work-samuel"]);
    }
    return result("samuel", "«Samuel entre mundos» es una novela de fantasía juvenil y portal fantasy: Samuel Osborne descubre su vínculo con Noveris, un mundo donde la magia tiene reglas y exige un coste real.", ["work-samuel"]);
  }

  if (includesAny(q, ["libros ha publicado", "libros tiene", "sus libros", "obras", "novelas", "que libros", "ver los libros", "llevame a los libros", "ir a los libros"])) {
    return result("works", "Puedes empezar por Obras. Allí están «Las manecillas del recuerdo» y «Samuel entre mundos», con acceso a sus páginas y materiales de lectura.", ["works-hub", "work-manecillas", "work-samuel"]);
  }

  if (includesAny(q, ["quien es david", "sobre david", "biografia", "autor", "trayectoria"])) {
    return result("author", "La página de Autor reúne la biografía, trayectoria y obra de David Porto Díaz.", ["author"]);
  }

  if (includesAny(q, ["contactar", "contacto", "email", "correo", "entrevista", "medio", "periodista", "prensa", "kit de prensa", "podcast"])) {
    return result("press", "Para contacto profesional, entrevistas, reseñas o medios, la página de Prensa reúne los materiales y la vía de contacto adecuada.", ["press"]);
  }

  if (includesAny(q, ["evento", "eventos", "firma", "firmas", "feria", "agenda", "presentacion"])) {
    return result("events", "La página de Eventos y firmas reúne las fechas públicas disponibles y su contexto.", ["events"]);
  }

  if (asksMicrostory) {
    const { letrasComoEspada } = EDITORIAL_PUBLIC_FACTS.recognitions;
    return result(
      "microstory",
      `«${letrasComoEspada.submittedWork}» es el microrrelato de ${letrasComoEspada.holder} que ganó el ${letrasComoEspada.name} de ${letrasComoEspada.organizer} (${letrasComoEspada.year}) y que da título a la antología del certamen. El texto completo está publicado en la web, con la portada del libro y las fuentes oficiales del fallo.`,
      ["microstory-al-otro-lado", "awards"],
    );
  }

  if (asksAward) {
    const { letrasComoEspada } = EDITORIAL_PUBLIC_FACTS.recognitions;
    return result("awards", `Los premios y reconocimientos están reunidos en una página específica para poder comprobar cada mención con su contexto. El ${letrasComoEspada.result} del ${letrasComoEspada.name} (${letrasComoEspada.organizer}, ${letrasComoEspada.year}) corresponde al microrrelato «${letrasComoEspada.submittedWork}», que se puede leer completo en la web.`, ["awards", "microstory-al-otro-lado"]);
  }

  if (asksEditorialSubmission(q)) {
    return result("editorials", "Hay un directorio de editoriales que aceptan manuscritos. Úsalo para localizar opciones y comprobar sus condiciones antes de enviar una obra.", ["editorials-hub"]);
  }

  if (includesAny(q, ["convocatoria", "convocatorias", "concurso", "concursos", "certamen", "certamenes", "premios literarios", "presentar un relato", "presentar relato"])) {
    return result("opportunities", "El directorio de convocatorias reúne concursos, premios y oportunidades para escritores en una sola página.", ["opportunities"]);
  }

  if (includesAny(q, ["herramienta", "herramientas", "revisar texto", "revisar manuscrito", "escribir mejor", "recursos para escritores", "utilidades", "analizar texto", "analizar manuscrito"])) {
    return result("tools", "La sección de Herramientas reúne utilidades gratuitas para revisar texto, estructura y personajes y preparar publicación o materiales editoriales.", ["tools-hub"]);
  }

  if (asksRecommendation) {
    return result("recommendations", "La sección de Recomendaciones organiza lecturas por afinidades, temas y tipos de fantasía.", ["recommendations-hub"]);
  }

  if (includesAny(q, ["cuaderno", "articulo", "articulos", "blog", "escribe sobre", "ver el cuaderno", "ir al cuaderno"])) {
    return result("notebook", "El Cuaderno reúne los artículos y piezas editoriales de la web. Puedes entrar por el índice y seguir por tema.", ["notebook-hub"]);
  }

  if (includesAny(q, [
    "que puedo encontrar",
    "que hay en esta web",
    "por donde empiezo",
    "por donde empezar",
    "no se por donde empezar",
    "orientame",
    "orientar",
    "mapa de la web",
    "mapa del sitio",
    "todos los enlaces",
    "que enlaces",
    "que secciones",
    "secciones de la web",
  ])) {
    return result(
      "site-overview",
      "La web se organiza en cinco territorios principales: Obras, Autor, Cuaderno, Herramientas y Prensa. Si quieres verlo todo de una vez, el Mapa del sitio reúne los destinos públicos; si me dices si vienes a leer, escribir o buscar información sobre David, puedo afinar el camino.",
      ["site-map", "works-hub", "author", "notebook-hub", "tools-hub", "press"],
      { suggestions: SITE_SUGGESTIONS },
    );
  }

  return null;
}

// ---- Preguntas de lector sobre el catálogo -------------------------------------------------------------------------
// «¿Qué libros salen esta semana?», «novela negra en audiolibro», «libros para una niña de 8 años», «en qué orden leo La
// asistenta», «algo parecido a Harry Potter»: el registro del asistente solo conoce páginas fijas y las mandaba a Obras o
// a un «no encuentro nada» (25/12/2026). Aquí se traducen a los filtros que el catálogo ya entiende en su dirección.
const CATALOGUE = "/recomendaciones/";
const NOT_A_READER_QUESTION = /\b(david|porto|manecillas|samuel|noveris|manuscritos?|editorial(?:es)?|convocatorias?|concursos?|certamen|herramientas?|escrib\w*|publicar|publico|mandar|enviar|fragmentos?|capitulos?|firmas?|eventos?|premios?|prensa|entrevistas?|portales|portal|magia|cuaderno|articulos?|blog|web)\b/u;
const READER_WORDS = /\b(libros?|novelas?|comics?|mangas?|cuentos?|audiolibros?|ebooks?|kindle|sagas?|lecturas?|leer|leo|poemas?|poesia|recetas|biografias|regal\w*)\b/u;

const READER_GENRES = Object.freeze([
  [/\b(novela negra|policiac\w+|thrillers?|suspense|misterio|detectives?|crimen|crimenes)\b/u, "novela", "misterio-y-thriller", "misterio y thriller"],
  [/\b(ciencia ficcion|distopi\w+)\b/u, "novela", "ciencia-ficcion", "ciencia ficción"],
  [/\b(novelas? historicas?|ficcion historica)\b/u, "novela", "historica", "novela histórica"],
  [/\b(romantic\w+|romance|de amor|erotic\w+)\b/u, "novela", "romantica-y-erotica", "novela romántica"],
  [/\b(fantasia|fantastic\w+)\b/u, "novela", "fantasia", "fantasía"],
  [/\b(terror|de miedo)\b/u, "novela", "terror", "terror"],
  [/\bclasicos\b/u, "novela", "clasicos", "clásicos"],
  [/\bmangas?\b/u, "comic-y-manga", "manga", "manga"],
  [/\b(comics?|novelas? graficas?|tebeos?)\b/u, "comic-y-manga", "", "cómic"],
  [/\b(poesia|poemas?)\b/u, "poesia", "", "poesía"],
  [/\bteatro\b/u, "teatro", "", "teatro"],
  [/\b(cocina|recetas)\b/u, "cocina", "", "cocina"],
  [/\b(autoayuda|desarrollo personal)\b/u, "salud-y-crecimiento", "desarrollo-personal-y-autoayuda", "autoayuda"],
  [/\bbiografias\b/u, "historia-y-ensayo", "biografias-y-memorias", "biografías"],
]);
const READER_FORMATS = Object.freeze([
  [/\b(audiolibros?|escuchar)\b/u, "audiolibro", "audiolibro"],
  [/\b(kindle|ebooks?|electronicos?)\b/u, "ebook", "Kindle"],
  [/\btapa dura\b/u, "tapa-dura", "tapa dura"],
  [/\b(tapa blanda|bolsillo)\b/u, "tapa-blanda", "tapa blanda"],
]);
const AGE_BANDS = Object.freeze([[2, "edad-0-2", "de 0 a 2 años"], [5, "edad-3-5", "de 3 a 5 años"], [8, "edad-6-8", "de 6 a 8 años"],
  [12, "edad-9-12", "de 9 a 12 años"], [17, "edad-juvenil", "juvenil"]]);

function catalogueLink(filters, title, excerpt, action = "Abrir el catálogo") {
  const hash = Object.entries(filters).filter(([, value]) => value)
    .map(([name, value]) => `${name}=${String(value).replace(/[%#&=\\<>"']/gu, " ").trim().replace(/\s+/gu, "+")}`).join("&");
  return { id: "catalogo-filtrado", url: CATALOGUE + (hash ? `#${hash}` : ""), title, excerpt, action };
}

function readerAge(q) {
  const years = q.match(/\b(\d{1,2})\s*anos\b/u);
  if (years && Number(years[1]) < 18) return AGE_BANDS.find(([limit]) => Number(years[1]) <= limit);
  if (/\b(adolescentes?|juveniles|juvenil)\b/u.test(q)) return AGE_BANDS[4];
  if (/\bbebes?\b/u.test(q)) return AGE_BANDS[0];
  if (/\b(infantil(?:es)?|ninos?|ninas?)\b/u.test(q)) return [0, "", "infantil y juvenil"];
  return null;
}

// Lo que va tras la fórmula, con sus tildes: «¿En qué orden leo La asistenta?» → «La asistenta».
function topicAfter(query, formula) {
  const clean = String(query).normalize("NFC").replace(/[¿?¡!«»"]/gu, " ").replace(/\s+/gu, " ").trim();
  const match = foldQuery(clean).match(formula);
  if (!match) return "";
  return clean.slice(match.index + match[0].length).trim().replace(/[.,;:]+$/u, "");
}

// Palabras que no dicen qué libro se busca. Lo que quede tras quitarlas (y los filtros) es lo que hay que buscar aparte.
const READER_FILLER = new Set(("a al algo alguna alguno algun algunas algunos años anos busco buscar buena buenas bueno buenos con cual cuales cualquier "
  + "de del el en es estilo euros gustaria hay hasta hija hijo juvenil la las le leer leo lectura lecturas libro libros lo los maximo mas me mejor mejores menos "
  + "mi mis muy necesito novela novelas o para parecida parecidas parecido parecidos por que quiero quisiera recomendada recomendadas recomendado "
  + "recomendados recomiendame recomiendas regalar regalo saga sagas ser similar similares sobre son su teneis tenga tengan tengo tienen tienes tipo un una unas "
  + "unos ver y").split(" "));
const READER_FILTER_WORDS = [/\b\d{1,3}\b/gu, /\b(proxim\w+|futuros?|novedades|lanzamientos|nuev[oa]s|recien|ultim[oa]s|salir|salen?|van|barat\w+|vendid[oa]s?|valorad\w+|best ?sellers?)\b/gu,
  /\b(infantil(?:es)?|ninos?|ninas?|bebes?|adolescentes?|juveniles|cuentos?)\b/gu];

// ¿Dice algo la pregunta que los filtros no recojan? «novela histórica ambientada en Roma» sí; «libros de fantasía», no.
function readerLeftover(q) {
  let rest = q;
  for (const [pattern] of [...READER_GENRES, ...READER_FORMATS]) rest = rest.replace(new RegExp(pattern.source, "gu"), " ");
  for (const pattern of READER_FILTER_WORDS) rest = rest.replace(pattern, " ");
  return rest.split(/[^\p{L}\p{N}]+/u).filter((word) => word && !READER_FILLER.has(word)).join(" ");
}

// Con edad, el catálogo ya usa sus dos filtros: el género va como texto, con la palabra que sus libros llevan.
const GENRE_AS_TEXT = Object.freeze({ "misterio-y-thriller": "misterio", "romantica-y-erotica": "romántica", historica: "histórica" });

/** Respuesta con enlaces al catálogo para una pregunta de lector, o null si no lo es.
 *  `search` es lo que además se busca en el índice de la web y `prefer` qué páginas interesan de lo encontrado. */
export function resolveReaderQuery(query) {
  const q = foldQuery(query).replace(/[¿?¡!«»".,;:]/gu, " ").replace(/\s+/gu, " ").trim();
  if (!q || NOT_A_READER_QUESTION.test(q)) return null;

  const order = topicAfter(query, /\b(?:en que orden|cual es el orden|orden de (?:lectura|publicacion)|orden para leer)\b(?: (?:se|debo|hay que|puedo|tengo que))*(?: (?:leo|leen|leerlos|leer|lee|van))?(?: de(?= (?:los|las|la)\b))?(?: (?:los libros|las novelas|la saga|la serie))?(?: del?\b)?/u);
  if (order.length > 2) {
    return { intent: "reader-order", search: order, prefer: ["/recomendaciones/sagas/", "/recomendaciones/autores/", "/recomendaciones/libros/"],
      answer: `Esto es lo que hay de «${order}». En la ficha de cada libro de una saga, «Siguiente» lleva al tomo que toca después.`,
      links: [catalogueLink({ q: order }, `«${order}» en el catálogo`, "Todos sus libros, con fecha, formato y precio.")] };
  }

  const similar = topicAfter(query, /\b(?:parecid\w+|similar(?:es)?|del estilo|al estilo) (?:a|de) (?:los libros de |los de |las novelas de |las de |la saga )?/u);
  // «Parecidas a la fantasía juvenil» nombra un género, no un libro: sigue hacia los filtros.
  if (similar.length > 2 && readerLeftover(foldQuery(similar))) {
    return { intent: "reader-similar", search: similar, prefer: ["/recomendaciones/parecidos/", "/recomendaciones/libros/", "/recomendaciones/autores/"],
      answer: `Para encontrar algo parecido a «${similar}», empieza por su ficha: al final tiene «También te puede interesar», con libros de su mismo género.`,
      links: [catalogueLink({ q: similar }, `«${similar}» en el catálogo`, "Sus ediciones y los libros relacionados.")] };
  }

  // «Quiero algo de terror» o «¿qué sale hoy?» no dicen «libro», pero en esta web solo pueden pedir eso.
  const genre = READER_GENRES.find(([pattern]) => pattern.test(q));
  if (!genre && !READER_WORDS.test(q) && !/\b(novedades|lanzamientos|mas vendid[oa]s?)\b/u.test(q) && !/\bque (?:sale|salen)\b/u.test(q)) return null;

  if (/\besta semana\b/u.test(q) && !/\bvendid/u.test(q) || /\b(?:sale|salen)\b.*\b(?:hoy|manana)\b/u.test(q)) {
    return { intent: "reader-week", search: "", prefer: [], answer: "Aquí están los libros que salen esta semana en España, día por día.",
      links: [{ id: "novedades-semana", url: "/recomendaciones/novedades-de-la-semana/", title: "Libros que salen esta semana", excerpt: "Por día de salida, con editorial y edición.", action: "Ver la semana" },
        catalogueLink({ estado: "proximos" }, "Próximos lanzamientos", "Lo que llega después, por fecha.")] };
  }

  const filters = {}, used = [];
  const age = readerAge(q);
  if (age) {
    Object.assign(filters, { grande: "infantil-y-juvenil", tipo: age[1] });
    used.push(age[2]);
    if (genre) { filters.q = GENRE_AS_TEXT[genre[2]] || genre[3]; used.push(genre[3]); }
  } else if (genre) {
    Object.assign(filters, { grande: genre[1], tipo: genre[2] });
    used.push(genre[3]);
  }
  const format = READER_FORMATS.find(([pattern]) => pattern.test(q));
  if (format) { filters.formato = format[1]; used.push(format[2]); }
  const price = q.match(/\b(?:menos de|hasta|por debajo de|maximo(?: de)?|no mas de|por) (\d{1,3})\s*(?:€|euros?)/u);
  const limit = price ? Number(price[1]) : /\bbarat\w+\b/u.test(q) ? 10 : 0;
  if (limit) { filters.precio_max = String(limit); used.push(`hasta ${limit} €`); }
  if (/\b(proximos?|proximamente|proximas?|van a salir|por salir|salen en|salen el|futuros?)\b/u.test(q)) { filters.estado = "proximos"; used.push("próximos lanzamientos"); }
  else if (/\b(novedades|nuevos|nuevas|recien|ultimos|ultimas)\b/u.test(q)) { filters.estado = "novedades"; used.push("novedades"); }
  if (/\b(mas vendid[oa]s?|best ?sellers?)\b/u.test(q)) { filters.orden = "ventas"; used.push("los más vendidos primero"); }
  else if (/\b(mejor valorad\w+|mejores)\b/u.test(q)) { filters.orden = "valoracion_desc"; used.push("los mejor valorados primero"); }
  if (!used.length) return null;

  const summary = used.join(" · ");
  return { intent: "reader-catalogue", search: readerLeftover(q) ? query : "", prefer: ["/recomendaciones/libros/", "/recomendaciones/sagas/"],
    answer: `He preparado el catálogo con lo que he entendido: ${summary}. Allí puedes afinar por formato, precio, edad y fecha.`,
    links: [catalogueLink(filters, `Catálogo: ${summary}`, "Libros con esos filtros ya puestos.")] };
}
