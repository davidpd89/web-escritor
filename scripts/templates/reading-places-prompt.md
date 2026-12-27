Busca en internet actual (reseñas y prensa cultural, Wikipedia, web de la editorial y del autor, entrevistas, guías y rutas literarias) dónde transcurre cada uno de estos libros. Usa tu memoria solo para lo que confirmes ahí.

Es para el atlas literario de davidportodiaz.com, una web española de libros: quien prepara un viaje a una ciudad o un pueblo busca qué novelas pasan allí y qué sitios puede visitar. Escribe en español de España, en tono informativo, sin adjetivos de promoción.

Libros:

{{LIBROS}}

Responde con un único bloque ```json con este objeto, sin texto fuera del bloque:

```json
{
  "slug": "{{SLUG}}",
  "libros": [
    {"id": "el mismo id del libro", "lugares": [
      {"ciudad": "nombre en español del pueblo o ciudad real", "pais": "España", "sitio": "calle, plaza, edificio, barrio o paraje concreto que sale en el libro, o null",
       "que": "12-35 palabras: qué pasa allí en el libro o qué papel tiene ese lugar, sin desvelar el final", "certeza": "alta", "fuente": "https://... página que lo dice"}
    ]}
  ]
}
```

Reglas:
- Una entrada por cada libro de la lista, con su `id` exacto. Si transcurre en un lugar inventado, no tiene lugar (ensayo, técnica, recetas) o no lo encuentras, `"lugares": []`. Es mejor dejarlo vacío que suponerlo.
- Solo lugares reales donde pasa la historia o de los que trata el libro. No valen la ciudad donde nació el autor, la de la editorial ni la de la presentación.
- Si el lugar inventado se basa en uno real reconocido por el autor o la crítica, pon el real y dilo en `que`.
- De 1 a 6 lugares por libro, los que más pesan en la historia. Varios sitios de la misma ciudad son entradas distintas.
- `certeza`: «alta» si la fuente lo dice de este libro; «media» si es una deducción. No uses la sinopsis de una tienda como fuente.
- `fuente`: la URL https completa de la página consultada que habla de este libro y de ese lugar. Nunca Amazon ni davidportodiaz.com.
- Sin enlaces ni Markdown dentro de `que`.
