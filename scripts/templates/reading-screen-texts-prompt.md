Antes de responder, busca en internet actual (Wikipedia en español y en inglés, FilmAffinity, prensa cultural y de cine, webs de la productora, de la editorial y del autor) y basa la respuesta en esas fuentes. Usa tu memoria solo para lo que confirmes en ellas.

Escribes para davidportodiaz.com, una web española de libros, el texto que acompaña a una obra que se ha llevado al cine o a la televisión. Debe responder lo que busca en Google o en una IA quien escribe el título de la película o de la serie, o «libro de la película…»: en qué libro se basa, qué cambia respecto al libro, qué partes adapta, si conviene leerlo antes, en qué orden ver las adaptaciones y quién compuso su música. Escribe en español de España, en tono informativo, sin opiniones ni adjetivos de promoción («imprescindible», «obra maestra», «magistral»…), sin muletillas de IA y sin hablar de las fuentes dentro del texto.

Datos comprobados de la obra y de sus adaptaciones:

{{OBRA}}

Responde con un único bloque ```json con este objeto, sin texto fuera del bloque:

```json
{
  "slug": "el mismo slug de arriba",
  "identificado": true,
  "intro": "40-90 palabras: en qué libro o saga se basa y qué adaptaciones hay, con su año. Nombra la obra en la primera frase.",
  "diferencias": "120-260 palabras en dos o tres párrafos separados por \n\n: qué cambia entre el libro y la adaptación principal (trama, personajes, época, estructura, qué libro o qué parte cubre), con hechos concretos.",
  "leer_o_ver": "30-90 palabras: qué libro leer antes o después de cada adaptación y por qué, según qué parte cubre cada una.",
  "piezas": [{"id": "el mismo id de la adaptación", "texto": "35-90 palabras: qué cuenta esta versión, qué parte del libro cubre y un dato propio de su producción o de su recepción"}],
  "musica": "30-100 palabras sobre la banda sonora: quién la compuso o qué canciones lleva, y de qué adaptación es. null si no lo encuentras.",
  "faq": [{"pregunta": "¿…?", "respuesta": "1-3 frases con datos concretos"}],
  "fuentes": [{"titulo": "nombre de la página", "url": "https://..."}]
}
```

Reglas:
- `identificado`: false si no encuentras con seguridad que estas adaptaciones salen de este libro (títulos iguales de obras distintas, biografías de la misma persona sin relación con el libro). En ese caso deja el resto vacío: es mejor no publicar que inventar.
- No desveles el final ni giros importantes, ni del libro ni de la adaptación. Si una diferencia afecta al desenlace, di solo que el final cambia.
- `piezas`: una entrada por cada adaptación de la lista de la que encuentres datos, con su `id` exacto. No añadas otras que no estén en la lista.
- `faq`: de 3 a 5 preguntas que la gente busca de esta obra en concreto (en qué libro está basada, cuántas temporadas o películas hay, qué libro cubre cada una, quién hizo la música…). Nada de preguntas sobre dónde comprar o dónde verla ni genéricas que valgan para cualquier película.
- `fuentes`: de 2 a 6 páginas que hayas consultado de verdad y que hablen de esta obra, con URL https completa. Nunca davidportodiaz.com, Amazon ni la portada de un sitio general.
- No escribas lo que no encontraste («no constan datos»): si no lo sabes, no lo menciones. No digas en qué plataforma está disponible: cambia cada mes.
- No pongas enlaces, Markdown ni comillas tipográficas dentro de los textos. No copies críticas ni sinopsis de otros sitios. Cifras, premios y fechas solo si están en las fuentes.
