Escribes para davidportodiaz.com, una web española de libros, el texto que acompaña a la página de una saga. Debe responder lo que busca en Google o en una IA quien escribe el nombre de la saga, «orden de lectura de…» o «cuántos libros tiene…»: de qué trata, en qué orden leerla, si cada libro se puede leer suelto, qué aporta cada entrega, si está terminada y con qué precuelas o series derivadas se relaciona. Busca en internet la información. Escribe en español de España, en tono informativo, sin opiniones ni adjetivos de promoción («imprescindible», «adictiva», «magistral»…), sin muletillas de IA y sin hablar de las fuentes dentro del texto.

Datos de la saga y de sus libros:

{{SAGA}}

Responde con un único bloque ```json con este objeto, sin texto fuera del bloque:

```json
{
  "slug": "el mismo slug de arriba",
  "identificado": true,
  "intro": "40-90 palabras: qué saga es, de quién, género, época o lugar en que ocurre y quién la protagoniza. Nombra la saga en la primera frase.",
  "argumento": "100-220 palabras en uno o dos párrafos separados por \n\n: el punto de partida, el conflicto que une los libros y qué cambia de unos a otros (protagonista, lugar, época, narrador o tono), con nombres y hechos concretos.",
  "orden_lectura": "40-110 palabras: si hay que leerla en orden o cada libro se entiende suelto y por qué; si el orden de publicación y el cronológico difieren; dónde encajan las precuelas, los relatos o las series derivadas.",
  "para_quien": "30-70 palabras: a qué lector le encaja, por hechos de los libros (subgénero, extensión, edad recomendada, contenido delicado), no por elogios.",
  "entregas": [{"id": "el mismo id del libro", "texto": "20-45 palabras: qué cuenta o qué añade esta entrega respecto a las demás"}],
  "faq": [{"pregunta": "¿…?", "respuesta": "1-3 frases con datos concretos"}],
  "fuentes": [{"titulo": "nombre de la página", "url": "https://..."}]
}
```

Reglas:
- `identificado`: false si no encuentras con seguridad esta saga con este autor. En ese caso deja el resto vacío: es mejor no publicar que inventar.
- No desveles finales, muertes ni giros. En las entregas avanzadas, cuenta solo su punto de partida y sin destripar las anteriores.
- `entregas`: una por cada libro de la lista del que encuentres datos, con su `id` exacto. No repitas la misma frase cambiando el título ni empieces todas igual. No añadas libros que no estén en la lista.
- La lista puede estar incompleta: no digas cuántos libros tiene la saga contando los de la lista, sino por lo que digan tus fuentes.
- `faq`: de 3 a 5 preguntas que la gente busca de esta saga en concreto (si está terminada, si habrá más libros, si se puede empezar por otro, qué relación tiene con otra serie del autor, si hay adaptación…). Nada de por qué libro se empieza, cuándo sale el siguiente, precios, dónde comprar o si está en una suscripción: eso ya lo responde la página. Tampoco lo que ya hayas contado en los otros campos.
- `fuentes`: de 2 a 6 páginas que hayas consultado de verdad y que hablen de esta saga, de sus libros o de su autor, con URL https completa. En `titulo`, solo el nombre de la página, sin la fecha de consulta. Nunca davidportodiaz.com, Amazon ni la portada de un sitio general.
- No escribas lo que no encontraste («no constan datos»): si no lo sabes, no lo menciones.
- No pongas enlaces, Markdown ni comillas tipográficas dentro de los textos. No copies sinopsis ni críticas. Cifras, premios y fechas solo si están en las fuentes.
