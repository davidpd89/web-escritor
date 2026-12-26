# Sinopsis cortadas en «…» y biografías con título crudo (26/12/2026)

Clases 9 y 8 de `.ci/repaso-final-web-2026-12-25.md`.

## Sinopsis (clase 9)
- Medido en `data/reading-catalogue/libros` (main 8bc92d78c57): **26 publicadas** (24 del repaso más 2 nuevas) + 2
  borradores cuya única sinopsis es la `sinopsis_breve`, que acaba en «…» (es un extracto). La ficha la pinta entera.
- Regla que las dejaba pasar: `reading_sinopsis_corte.repara_sinopsis_cortada` descartaba la completa cortada y
  dejaba la breve (la prueba `test_si_queda_demasiado_corta…` lo fijaba), el detector solo miraba la completa, y las
  colas (`sin_sinopsis` de sinopsis_almacen / reading-amazon-audit) solo releen libros sin breve ni completa: nunca
  volvían a leerse.
- Arreglo en origen: `solo_breve_cortada()` entra en `detecta_sinopsis_cortada` (contrato del catálogo y regla
  `sinopsis_cortada` de reparar_en_origen, la que corre en la carga) y el reparador quita breve, tipo y fuente: la ficha
  vuelve a la cola de lectura. No se inventa nada: ninguna de las 26 tenía la completa en los registros de Amazon
  (24 con registro, sin `sinopsis_amazon`; `sinopsis_v` viejo → `releer()` las vuelve a leer).
- Datos: `python scripts/reading_sinopsis_corte.py --aplicar` → 28 fichas, 84 líneas quitadas en 21 trozos;
  después el detector da 0.

## Biografías (clase 8)
- 7 ficheros de `data/reading-author-texts/` con «Título: N (…)» (berta-gonzalez-saavedra, brian-mcclellan,
  catherine-lacey, diego-galan-casado, pio-moa, sonia-andujar, vvaa-varios-autores; 4 en `biografia`, 3 en `faq`).
  El 8.º del repaso (anna-teixidor) ya estaba corregido en main.
- Regla: `reading-author-texts.py payload()` quitaba el paréntesis de colección de Amazon y dejaba su número
  («Nueva York: 6 (La Línea…)» → «Nueva York: 6»); el modelo lo copiaba y `validate` no lo miraba.
- Arreglo: payload con `display_title`; `validate` aplica `sin_numero_de_coleccion` a intro, biografía, motivos y faq.
  Los 7 ficheros, reparados con la misma función (7 líneas).
- Fuera de alcance: `descripcion` de `data/reading-authors.json` (754 autores con títulos crudos en la plantilla
  «Libros de X incluidos…»; solo se pinta en autores no bibliográficos). Queda anotado.

## Verificado
- pytest: test_reading_sinopsis_cortada (+3, contrato del catálogo incluido), test_reading_author_texts (+4),
  test_reading_amazon_audit, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas,
  test_git_rutas_nul y los 9 restantes de `puerta_previa --lista` (16 en total): verdes.
- `import-reading-sheet.py --check`: OK.

## Pendiente
- Tras el despliegue: comprobar en real una ficha (p. ej. isbn-9788410362697) sin la sinopsis «…».
- Ver cuántas de las 26 recupera la cola (sinopsis_almacen / auditoría de Amazon).
