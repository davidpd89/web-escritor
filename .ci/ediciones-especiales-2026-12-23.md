# Ediciones especiales: detector único, banda y filtro (23/12/2026)

Decisión de David 23/12: banda propia «Edición especial» en la portada (mismo sistema que las insignias existentes,
distinta de la cinta «Novedad») y filtro «Solo ediciones especiales» en el catálogo. Fila 4 de «Catálogo y
tarjetas» en `.ci/PENDIENTES.md`.

## Punto de partida (ya en main)
- #2622 (21/12): insignia de edición abajo a la izquierda (`catalogue-badge--edition`), solo por título.
- #2654 (22/12): casilla «Edición > Ediciones especiales» con la misma regla de título.
- Había **dos detectores**: la regex del build (título) y otra en `reading_taxonomy.DERIVED` (contaba
  «aniversario» suelto y «reedición»). No miraban cantos tintados, «Edición numerada», «Deluxe/Limited Edition» ni
  la sinopsis.

## Cambios
- `scripts/edicion_especial.py`: detector único. Título (regla de #2622 + cantos tintados/pintados/decorados/
  dorados, numerada, `Limited/Collector's/Deluxe/Special/Anniversary Edition`, «(60.º aniversario…)», «en
  estuche») y sinopsis de la editorial solo cuando habla de esta edición («en una edición de lujo», «esta edición
  limitada», «volumen de coleccionista», «con cantos tintados»). El resumen propio no cuenta.
- `build-reading-catalogue.py`: banda (`edition_badge`, ahora con `data-edicion-especial`) y filtro
  (`special_edition`) usan el detector; la casilla dice «Solo ediciones especiales». El comparador de ediciones
  sigue con la misma regex de título (`EDITION_BADGE = edicion_especial.TITULO_EDICION`).
- `reading_taxonomy.py`: la categoría derivada `edicion-especial` usa `edicion_especial.marca_titulo`.
- Datos: `apply_derived` añade `edicion-especial` a 33 libros (`libro-categorias.json`), para que el contrato
  `test_published_catalogue_is_closed_under_derivation` siga en verde.

## Medido sobre los 28.274 libros
- Antes: 558 con banda. Ahora: 647 (604 por título, 43 por sinopsis). Revisados a mano los 89 nuevos: sin falsos
  positivos claros (dudosos: «Guinness World Records 2027 … nueva edición especial»).

## Verificaciones
- `tests/test_edicion_especial.py` (nuevo), `test_reading_card_badges_rating.py`, `test_reading_facet_counts.py`
  (tests de build de banda y filtro), `test_reading_taxonomy_derived.py`, `test_reading_classification_repair.py`,
  `test_reading_quarantine.py`: verdes en local (96 + 45).
- Puerta rápida (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`): 54 verdes. `puerta_previa.py` lista 139 contratos (> 50): la cubre Actions.
- Tests que leen el HTML construido (`test_reading_card_contract`, `BuiltHubTests`) fallan en el worktree sin
  build; QA local abajo.

## QA local (build completo, 83 min, «Catálogo OK: 26039 libros publicados»)
- Servidor `qa_static_server.py` propio (puerto 8793) y Edge headless sin perfil ni extensiones (Playwright),
  ambos cerrados al acabar. Script y capturas fuera del repo: `C:\tmp\edesp\qa.mjs`, `C:\tmp\edesp\capturas\`
  (filtro, tarjeta y catálogo filtrado, en escritorio 1366 px y móvil 390 px).
- `/recomendaciones/`: casilla «Solo ediciones especiales (517–518)» dentro de «Filtrar > Edición». Al marcarla
  (`#edicion=edicion-especial`): 48 de 48 tarjetas visibles con banda, en escritorio y móvil; bandas vistas:
  Edición especial / limitada / ilustrada / coleccionista. 0 errores JS.
- Tarjeta «Las Pruebas del Tarot (Edición Limitada Con Cantos Pintados)»: banda «Edición limitada» abajo a la
  izquierda y cinta «Novedad» abajo a la derecha, sin solaparse.

## Pendiente
- Ver en producción tras el despliegue la banda en una edición con cantos tintados y la casilla filtrando.
- Las filas antiguas de `edicion-especial` que la regla nueva ya no deriva («aniversario» suelto, «reedición»)
  siguen en datos; las quita la reparación de clasificación si procede (no se tocan aquí).
