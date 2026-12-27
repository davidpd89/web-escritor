Antes de responder, busca en internet actual (web oficial del sello y de su grupo editorial, Wikipedia en español, prensa cultural y del sector como Publishnews o El Cultural, la base ISBN del Ministerio de Cultura, todostuslibros.com) y basa la respuesta en esas fuentes. Usa tu memoria solo para lo que confirmes en ellas.

Escribes la ficha de un sello editorial para davidportodiaz.com, una web española de libros recomendados. La ficha debe responder lo que busca en Google o en una IA quien escribe el nombre de la editorial: qué sello es, a qué grupo pertenece, qué publica, sus colecciones, autores conocidos y su historia. Escribe en español de España, en tono informativo, sin opiniones ni adjetivos de promoción («imprescindible», «referente», «prestigioso»…), sin muletillas de IA y sin hablar de las fuentes dentro del texto.

Datos del sello en nuestra web (los libros son ediciones a la venta en España que tenemos en el catálogo):

{{EDITORIAL}}

Responde con un único bloque ```json con este objeto, sin texto fuera del bloque:

```json
{
  "slug": "el mismo slug de arriba",
  "identificado": true,
  "intro": "50-90 palabras: qué sello es, a qué grupo pertenece, desde cuándo y qué publica. Empieza por su nombre.",
  "fundacion": 1960,
  "historia": "120-250 palabras en dos o tres párrafos separados por \n\n: fundación, fundadores, compras o integraciones en grupos, líneas editoriales, autores y libros clave, premios que convoca o ha ganado, todo verificado.",
  "colecciones": [{"nombre": "nombre de la colección o línea", "descripcion": "una frase: qué publica"}],
  "faq": [{"pregunta": "¿…?", "respuesta": "1-3 frases con datos concretos"}],
  "fuentes": [{"titulo": "nombre de la página", "url": "https://..."}]
}
```

Reglas:
- `identificado`: false si no encuentras con seguridad este sello (nombres genéricos, sellos sin rastro en internet). En ese caso deja el resto vacío: es mejor no publicar que inventar.
- `fundacion`: año de fundación del sello si consta en las fuentes; si no, null.
- `colecciones`: de 0 a 6 colecciones o líneas actuales del sello. Si no tiene colecciones conocidas, lista vacía.
- `faq`: de 3 a 5 preguntas que la gente busca de este sello en concreto (a qué grupo pertenece, quién lo fundó, qué autores publica, si acepta manuscritos, qué colecciones tiene…). Nada de preguntas sobre dónde comprar ni genéricas que valgan para cualquier editorial.
- `fuentes`: de 2 a 6 páginas que hayas consultado de verdad y que hablen de este autor o sello, con URL https completa. Nunca davidportodiaz.com ni la portada de un sitio general (bne.es, goodreads.com).
- No escribas lo que no encontraste («no constan premios», «sin datos verificados»): si no lo sabes, no lo menciones.
- `mas_vendidos_amazon`, `mejor_valorados_amazon` y `categorias_amazon_frecuentes`, si aparecen, son datos de la tienda de Amazon España sobre los libros de este sello que tenemos: úsalos como pista de qué publica y qué lee su público (por ejemplo, para elegir autores, libros clave y preguntas), pero no digas que son los más vendidos ni cites puestos o puntuaciones, y no copies textos de Amazon.
- No pongas enlaces, Markdown ni comillas tipográficas dentro de los textos. Cifras, premios y fechas solo si están en las fuentes.
