# Fuente 2: bibliografía de los autores del catálogo (2026-12-15)

## Hallazgo
La fuente ya existía (`semillas_autores`, #1546): entra en el mismo embudo como semilla `fuente: autor`. Lo que fallaba era el reparto: tope propio de 100 peticiones y 2 páginas por autor, orden alfabético entre los nunca buscados, y solo 609 de 3.880 autores recorridos (estado `catalogo-estado`, 15/12; 17 semillas de autor en cola).

## Medición
- 3.880 autores con ficha; **2.255 (58 %) tienen ≤2 libros** (477 con 1, 1.778 con 2).
- Prueba en seco con la Creators API real (hasta 10 páginas, mismos filtros `author_seed_isbns`; sin escribir nada):

| Autor | En catálogo | Ediciones en español en Amazon | Nuevas |
|---|---|---|---|
| Lucía Lago | 2 | 2 | 1 |
| Marc Guggenheim | 2 | 11 | 9 |
| José Carlos Ruiz | 2 | 63 | 61 (incluye homónimos: libros de texto de SM) |
| Jeffrey Brown | 1 | 17 | 16 |
| Takamasa Moue | 2 | 11 | 10 |

Total 97 candidatos nuevos para 5 autores. Muestra revisada a mano: legítimos Star Wars de Jeffrey Brown, Akane Banashi, Guggenheim (Planeta Cómic); sospechosos: cómics de Panini donde Guggenheim es colaborador y los libros de texto de un homónimo de José Carlos Ruiz.

## Cambio
- `semillas_autores`: parámetro `cobertura`; entre los autores que tocan, los menos cubiertos del catálogo primero (el último recorrido sigue en `autores`/`paginas`).
- Sin tope propio: 10 páginas (el máximo que sirve Amazon) y sin `peticiones` fijas; cupo = mitad de lo que queda de la noche (la otra mitad resuelve lo encolado) y el 429/Retry-After lo gestiona el cliente (`errors`).
- Config `data/reading-intake-config.json`: `semillas_autores` sin `peticiones`, `paginas: 10`. Sin tocar workflows.

## Comprobado
`pytest tests/test_catalogo_amazon.py tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py`: 138 pasan (incluido el test nuevo de orden por cobertura). Prueba en seco real, arriba.

## Pendiente
- CI de la PR y la primera carga real tras fusionar (revisar `report.semillas_autores` y la cuarentena).
- Homónimos: el autor se casa por nombre completo normalizado; si la cuarentena muestra ruido (libros de texto, colaboradores), añadir filtro por rol/editorial en `author_seed_isbns`.
- Autor sin ficha (`n-…`) no se amplía aquí.

## Prompt para seguir
«Lee .ci/samuel-fuente2-2026-12-15.md. Tras la primera carga con la PR fusionada, mira semillas_autores en el informe y los motivos de cuarentena de fuente 'autor'; si hay ruido de homónimos, endurece author_seed_isbns con test. Una tarea, PR con auto-merge.»
