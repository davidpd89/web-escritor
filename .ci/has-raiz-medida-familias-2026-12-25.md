# :has() con sujeto html/body: medida por familia y primera hoja (v1-identity.css), 25/12/2026

Sigue a #3040 (`.ci/medida-movil-2026-12-25.md`). Trinquete `tests/test_css_has_raiz.py`: 542 → **437**.

## Método

- `scripts/medir-recalculo.mjs` (nuevo): web publicada, 390x844, CPU x4. Cuánto tarda el recálculo de estilo
  después de una escritura típica del DOM (meter o sacar un nodo en `<main>`), mediana de 40.
  Validado con el caso de #3040: con el `:has()` antiguo del radar, 67 ms por escritura; con el arreglo, 1,6 ms.
- «Solo esa»: se neutralizan con `--parche` todas las condiciones de la página **menos** una (sustituida por
  `[data-nunca]`). Así se ve lo que cuesta cada una sola; los costes salen casi aditivos.
- `medir-movil.mjs` (TBT/INP de carga) no sirve hoy para esto: la máquina va el doble de lenta que el 25/12 por la
  mañana (TBT del catálogo 831 ms frente a 416) y el ruido tapa la diferencia (catálogo sin los `body:has`:
  TBT 831→862, INP filtros 448→400).
- `scripts/comparar-aspecto.mjs` (nuevo): antes = `origin/main` y después = árbol de trabajo, servidos en local.
  Compara la captura de página entera y el estilo calculado (27 propiedades y caja) de cada nodo y de sus
  ::before/::after, en 390, 768 y 1366. Control negativo: si se quita la marca de autor.html, salen 564 estilos
  distintos.

## Coste por escritura del DOM (ms, mediana) con cada condición sola

| Página (nodos) | Condición (hoja, nº reglas) | ms | Cambiable por marca estática |
|---|---|---|---|
| /editoriales/ (3.366) | editoriales.css `main#contenido[data-editoriales-directory]` (82) | **175** | sí (build-editoriales.py) |
| /editoriales/ | editoriales.css `main#contenido[data-family=tool] .tool-findings-block>.spec-ledger` (39) | **48** | sí (hay que ver qué páginas) |
| /metodologia-editorial/ (409) | las dos de editoriales.css | 9,5 + 11,9 | sí |
| /universo/noveris/ (600) | noveris.css `main[data-family=lore]>#respuesta .lore-figure` (112) | **34** | sí |
| /universo/noveris/ | v1-shell.css, misma condición (24) | 6,3 | sí |
| /autor/ (759) | v1-identity.css `link[rel=canonical][href=…/autor]` (105) | **26** | **hecho en esta PR** |
| /herramientas/ (632) | herramientas-index.css `main[data-family=tools-hub]` (70) | **21** | sí |
| /clubes-de-lectura/samuel-entre-mundos/ (604) | clubes-samuel.css `main[data-family=lore]>#guia-rapida` (101) | **20** | sí |
| idem | noveris.css (112) / v1-shell.css (24) | 13 / 6 | sí |
| catálogo /recomendaciones/ (9.558) | 5 `body:has()` de v1-recommendations.css + 3 de reading-catalogue.css | 0–4,8 cada una, 21 en total | solo las estáticas (`.catalogue-mobile-tools`, `.catalogue-community__join--telegram`); `.catalogue-refine[open]`, `.assistant-widget__launcher` y `.dp-guia-aviso` cambian en vivo |
| todas | v1-base.css `html.v1:has(dialog:modal)` (1) | 0,8–3,6 | no: es el menú abierto (ver #3040, causa 2) |
| catálogo, autor, herramientas, editoriales | v1-shell.css (lore) | 0–0,1 | sin ganancia fuera de Samuel/Noveris |

Todas a la vez en la página: catálogo 26,9→0; ficha 7,1→0; autor libros 13,5→0; editorial libros 12,1→0;
/autor 16,4→0; herramientas 13,8→0; clubes 14,2→0; Noveris 13,4→0; metodología 13,8→0; /editoriales/ 222→0.

v1-identity.css **no** la carga el catálogo: solo /autor, /al-otro-lado, premios, eventos y prensa.

## Hecho en esta PR (v1-identity.css)

- Las 105 reglas pasan de `html.v1[data-editorial-context="autor"]:has(link[rel="canonical"][href="…/autor"])`
  a `html.v1[data-editorial-context="autor"][data-autor-page]:is(html[data-autor-page])`. La especificidad sigue
  siendo (0,4,2) y las reglas no cambian. `autor.html` (estática, sin generador) lleva `<html … data-autor-page>`;
  `build-section-context-nav.py` conserva los atributos que ya tiene la etiqueta.
- /autor (publicada + parche con el cambio real), dos tandas: **27,5 → 0,4 ms** y **18,0 → 0,4 ms** por escritura.
- Aspecto: autor.html, premios.html y al-otro-lado: captura y estilos IGUALES en 390/768/1366.
- No hay bump de `?v=`: el despliegue pone la huella de contenido (ADR 0006).

## Verificaciones

- `tests/test_css_has_raiz.py` (5, con el nuevo `test_autor_sin_has_raiz`) y los 4 de «antes de cada push»: verdes.
- `check-asset-versions.py --solo-versionado`: OK.
- `puerta_previa.py`: 15 ok y 1 FALLA (`test-security-published-csp.py`), que necesita el árbol materializado.
  Lo cubre Actions.
- Incidencia: `check-asset-versions.py` **sin** `--solo-versionado` lanza `materializar_generados.py --asegurar`
  (el catálogo entero). Lo paré; además quedó un proceso huérfano (materializar + build-reading-catalogue) que maté.

## Pendientes (una PR por hoja, en este orden de ganancia)

1. editoriales.css (175 + 48 ms en /editoriales/): marca en `build-editoriales.py` y en las páginas de herramienta
   con `.spec-ledger`.
2. noveris.css + la regla gemela de v1-shell.css (34 + 6 ms).
3. herramientas-index.css (21 ms).
4. clubes-samuel.css (20 ms).
5. Catálogo: solo `body:has(.catalogue-mobile-tools)` y `body:has(.catalogue-community__join--telegram)`
   (unos 8 ms entre las dos). Las dinámicas y `dialog:modal` no se tocan.
