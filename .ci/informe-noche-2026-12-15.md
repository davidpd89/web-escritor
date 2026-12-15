# Informe de la noche 14→15/12/2026 (jefe)

## Hecho y comprobado (en GitHub)
- Fusionadas esta noche: #2269 reparadores, #2276 formatos Kindle/Audible (rebasada por mí dos veces), #2277 filtros móvil sin recarga (rebasada por mí; sin recorte de texto al reverificar), #2280, #2283 (docs), #2282 extensiones sin libros desactivadas (relancé Lighthouse, que había caído por tiempo; samuel40 arregló la regresión del filtro de páginas), #2281 datos de la carga (lote 1: 994 ediciones, 15 liberadas de cuarentena) y la PR de samuel41 (d1180b9c: despachar CI sobre una rama de datos ya fusionada no tumba el lote).
- Main: «Contratos en main tras fusionar» en success en cada pasada.
- Puerta local pre-push (reparar_en_origen, cobertura, gh_listas) funcionó en mis dos rebases.

## Fallos de la carga nocturna (medidos)
1. Lote 2 (run 49428211342): despacho de broken-links.yml a una rama de datos ya borrada (HTTP 422). Corregido por samuel41 (en main, sin comprobar aún en una carga real).
2. Lote 3 (run 49441665706) y PR de datos #2285: content-indexes (paginas) falla por 10 referencias a fotos de autores inexistentes (ai-yazawa, khalil-gibran, ludwig-wittgenstein, miguel-hernandez, william-blake). Samuel42 abrió #2286 «Ficha de autor: una foto sin fichero ya…» (en CI, sin comprobar).
3. Lotes 4 y 5 (02:56 y 03:00 UTC): success.
- Cuello medido: espera de runner de 1 h 14 min antes de arrancar el lote 1 (cupo de Actions saturado) y ~3,5 h de paso principal por lote. Sin mejora propuesta aún con cifra; remedir el 17/12 con `python .ci/medir-ci.py`.
- Lote 1: 3 en cuarentena (isbn-9788470749919, isbn-9788413197845 por título repetido; isbn-9781329655430 título ilegible). El artefacto reading-intake-review no trae nodos_sin_mapear.

## Pendiente (no comprobado)
- #2286 (fotos de autor) y #2285 (datos del lote 3): en CI. Si #2285 no se recupera, la sustituye la carga siguiente.
- Samuel37-39 dejó pendiente: precio y fechas sin libros en filtros numéricos, y coste de facetValues/cardFormats en el primer filtro móvil (cifra antes/después en .ci/samuel39-2026-12-15.md de su rama).
- Editoriales al diseño nuevo, ficha del libro, SEO: sin empezar.
- Cuotas: samuel con holgura (24 % semanal); portodiaz y codex sin cuota hasta el 16/12.
- 17/12: remedir CI; 18/12: descongelar con un cambio cada vez.

## Prompt para seguir
«Lee .ci/informe-noche-2026-12-15.md y .ci/PENDIENTES.md. Comprueba #2286 y #2285, que la carga de esta noche no repita los fallos 1 y 2, y lanza lo pendiente de filtros numéricos con un samuel.»
