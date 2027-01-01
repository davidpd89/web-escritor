# Check content indexes en rojo en main (01/01/2027)

Aviso del vigilante (17:15): 2 fallos seguidos. Último verde 700dfad33 (run 53150997742); primer rojo d7eb6c366
(run 53154768521); último rojo 7cb77c481 (run 53160459414).

## Causas (3) y arreglo en origen

1. **Tildes en `recomendaciones/autores/pagina/*`**: aparece con #3639 (d7eb6c366). La tarjeta del índice de autores muestra ahora la
   presentación de la ficha (`hub_text`), con títulos originales de obra («Minima moralia», «Linea nigra», «Cloaca maxima»,
   «Creo pero no practico», «Asi en la tierra…»). Ya eran títulos aceptados en la ficha del autor (campos `titulo*` de
   `data/reading-author-texts/`). Arreglo: `check-copy-tildes.py` (`card_fichas`) acepta en `autores/` y `editoriales/`
   (y sus páginas) los títulos de obra de las fichas que enlazan sus tarjetas (`catalogue-card__ficha`). La prosa sigue
   revisándose. Test: `tests/test_copy_tildes_context.py::IndiceDeAutoresTests`.
2. **`sitemap route missing from registry: /recomendaciones/entrevistas/alex-blau/`**: aparece con #3640 (7cb77c481), la primera
   entrevista publicada. Arreglo: `build-reading-catalogue.py` registra cada entrevista publicada (`reading-interview-<slug>`)
   y se añade la entrada a `data/content-registry.json`.
3. **`Libro automático sin registro de ingesta: isbn-9798177513492`** (libro de Alexander Blau, #3640): `entrevista_libro.py` daba
   de alta el libro sin su registro en `data/reading-intake-state.json`. Arreglo: nueva `registrar_ingesta()` que llama el script
   (fuente `entrevista`) y se añade el registro que faltaba.

## Verificaciones (locales)

- `pytest` de tildes (contexto y smoke), entrevista_herramientas y los 4 de «antes de cada push»: 104 pasados.
- `python scripts/import-reading-sheet.py --check`: «Importación OK» (antes: ValueError).
- `has_intake_record` da True para isbn-9798177513492.
- `check-navigation-coverage.py` no se puede pasar en local (no hay `sitemap.xml` generado): lo comprueba la CI.
- `puerta_previa.py`: 16 contratos; uno necesita páginas generadas (RuntimeError por memoria) y otro
  (test_carga_escribe_solo_lo_publicable) pasó de 300 s → los comprueba la CI. La relancé una vez por error y la paré.

## Pendiente / riesgos

- «Contratos en main» en rojo desde d7eb6c366 (run 53156006717), por #3639 y no por esto: test_muchos_autores_se_resumen
  (KeyError `descripcion_breve` en `hub_text` → `card_text`), test_every_new_tab_link_says_so y
  test_no_published_author_is_written_in_capitals. En local el primero no se puede comprobar (faltan las páginas generadas)
  y el tercero pasa. Si la PR cae en esos contratos, no es por este cambio: va como tarea aparte.
- El veredicto del run despachado sobre la rama lo sigue el jefe.
