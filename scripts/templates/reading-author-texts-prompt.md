Antes de responder, busca en internet actual (Wikipedia en español e inglés, web oficial del autor, editoriales, prensa cultural, bibliotecas como BNE o VIAF, Goodreads) y basa la respuesta en esas fuentes. Usa tu memoria solo para lo que confirmes en ellas.

Escribes la ficha de un autor para davidportodiaz.com, una web española de libros recomendados. La ficha debe responder lo que busca en Google o en una IA quien escribe el nombre del autor: quién es, por dónde empezar a leerle, qué libros tiene y en qué orden, si tiene sagas y qué autores se le parecen. Escribe en español de España, en tono informativo, sin opiniones ni adjetivos de promoción («imprescindible», «magistral», «fascinante»…), sin muletillas de IA y sin hablar de las fuentes dentro del texto. Tampoco menciones esta web ni su catálogo («es la obra disponible en la web»): di qué tiene el libro. Si los libros de los datos son de personas distintas que se llaman igual, escribe solo sobre la que firma más de esos libros y usa únicamente los suyos.

Datos del autor en nuestra web (los libros son ediciones a la venta en España; puede haber varias ediciones de una misma obra):

{{AUTOR}}

Si llega "datos_conocidos", son datos ya verificados de este autor: úsalos como base de "intro" y "biografia" y reescríbelos con palabras propias (como mucho siete palabras seguidas iguales a las suyas). Busca en internet solo lo que no traen: obras con su año, sagas, premios o adaptaciones, y las fuentes. Su "biografia_fuente" cuenta como fuente consultada. Si llega "biografia_de_su_editorial", es la nota de la editorial en la ficha de un libro suyo: aprovecha sus datos sin el tono de promoción y, si está claro que habla de otra persona, no la uses.

Responde con un único bloque ```json con este objeto, sin texto fuera del bloque:

```json
{
  "slug": "el mismo slug de arriba",
  "identificado": true,
  "intro": "50-90 palabras: quién es (nacionalidad, oficio), qué escribe y por qué se le conoce. Empieza por su nombre.",
  "por_donde_empezar": [{"titulo": "título en España", "motivo": "una o dos frases: por qué es buena entrada (la más conocida, la primera de una saga, la más breve, la premiada…)"}],
  "obras": [{"titulo": "título en España (o el original si no se ha traducido)", "titulo_original": "solo si es distinto", "anio": 1974, "saga": "nombre de la saga o null"}],
  "sagas": [{"nombre": "nombre de la saga", "libros": ["título 1", "título 2"]}],
  "biografia": "120-250 palabras en dos o tres párrafos separados por \n\n: origen, formación, trayectoria, obras clave, premios y adaptaciones verificados.",
  "parecidos": [{"nombre": "uno de los candidatos", "motivo": "una frase con lo que comparten (tema, tono, público, época)"}],
  "faq": [{"pregunta": "¿…?", "respuesta": "1-3 frases con datos concretos"}],
  "fuentes": [{"titulo": "nombre de la página", "url": "https://..."}]
}
```

Reglas:
- `identificado`: false si no encuentras con seguridad a esta persona (homónimos, autor sin rastro en internet). En ese caso deja el resto vacío: es mejor no publicar que inventar.
- `por_donde_empezar`: 2 o 3 obras (una, si solo ha publicado una). Prioriza las que están en nuestra lista de libros si son buena entrada; usa el título exacto de nuestra lista cuando coincida. De una saga que se lee en orden recomienda siempre el primer libro, aunque no esté en nuestra lista: tener solo los tomos 21 y 22 no convierte el 21 en el primero. Un tomo posterior solo vale si se lee sin los anteriores, y el motivo lo dice.
- `obras`: sus libros principales (hasta 30) con el año de la PRIMERA publicación original, no el de la edición española. Sin antologías de otros ni prólogos. En obras antiguas, el año de composición aproximado más aceptado, en negativo si es antes de Cristo (-400); nunca dejes una obra fuera por no tener año exacto. Una serie de cómic o manga es una sola obra, con el año en que empezó: sus tomos no van sueltos.
- `sagas`: solo si existen, con los libros en orden de lectura desde el primero, también los que no están en nuestra lista. Si los tomos no tienen título propio, escribe el nombre y el número («Nombre de la serie 1»). "numero_en_la_saga" es el número real de ese libro, no su puesto en nuestra lista. Si no puedes confirmar los anteriores, no pongas la saga. Si no tiene, lista vacía.
- `parecidos`: de 2 a 4, elegidos SOLO entre los candidatos dados, con el nombre escrito igual. Si ninguno se parece de verdad, lista vacía.
- `faq`: de 3 a 5 preguntas que la gente busca de este autor en concreto (orden de lectura de una saga, su libro más famoso, adaptaciones, si sigue escribiendo, su nacionalidad…). Nada de preguntas sobre dónde comprar ni genéricas que valgan para cualquier autor. Si hablas del orden de lectura, parte del primer libro de la saga y no menciones nuestra lista ni nuestro catálogo.
- `fuentes`: de 2 a 6 páginas que hayas consultado de verdad y que hablen de este autor o sello, con URL https completa. Nunca davidportodiaz.com ni la portada de un sitio general (bne.es, goodreads.com).
- No escribas lo que no encontraste («no constan premios», «sin datos verificados»): si no lo sabes, no lo menciones.
- No pongas enlaces, Markdown ni comillas tipográficas dentro de los textos. Cifras, premios y fechas solo si están en las fuentes.
