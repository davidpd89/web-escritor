# Check content indexes rojo en main: tilde en título de fuente de editorial (27/12/2026)

## Causa
- Rojo desde f5942ce0f (run 52126683796); último verde d33691ade (run 52121885455).
- Paso `check-copy-tildes.py`: `recomendaciones/editoriales/100-acres/index.html:159: "corazon"`, que viene del
  título de una fuente externa en `data/reading-publisher-texts/100-acres.json` («Telenovela: historias para el
  corazon - Librería Papelería Santander»). Entró con 5cbfc68de (#3324, artefactos generados) y se publicó en el
  primer montaje de índices posterior.
- La construcción publica títulos y URL de las fuentes tal como vienen (`PROSE_KEYS` en build-reading-catalogue.py).
  El comprobador ya eximía los `titulo*` del JSON en las fichas de autor, pero no en las de sello.

## Arreglo (clase, no el libro)
- `scripts/check-copy-tildes.py`: `own_title_words` también lee `data/reading-publisher-texts/<slug>.json` para
  `recomendaciones/editoriales/<slug>/index.html`. La prosa propia del sello sigue señalándose y repararse.
- Contrato: `tests/test_copy_tildes_context.py::FuentesDeEditorialTests` (100-acres exime la fuente; otro sello y
  la prosa siguen señalándose).

## Verificado
- pytest local: test_copy_tildes_context, test_reading_copy_tildes_smoke y la batería previa al push (95 ok).
- `scripts/puerta_previa.py`: todo en verde.
- content-index-check.yml en la rama: https://github.com/davidpd89/web-escritor/actions/runs/52137958442 (ver PR).

## Pendiente / avisos
- Main tiene «Contratos en main tras fusionar» en rojo (run 52115777107), por causas ajenas que siguen en la
  cabeza: `tests/test_catalogue_details_enlaces_toque.py` y `tests/test_css_has_raiz.py` (tope de :has() 10/9), y
  también `city_blocks` en build-atlas-pages.py. Lo lleva el jefe; puede frenar el auto-merge de esta PR.
