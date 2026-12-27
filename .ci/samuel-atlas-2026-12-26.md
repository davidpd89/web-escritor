# Atlas literario por ciudades (n20 → n22) — 26-27/12/2026

PR: https://github.com/davidpd89/web-escritor/pull/3270 (rama `samuel/atlas-ciudades`, **NO FUSIONAR**: en revisión de David).
Worktree: `C:/GIT/web-escritor/.worktrees/samuel-atlas`.

## n20 (26/12)
- `scripts/atlas_ciudades.py`: fases `wikidata`, `lugares`, `libros`, `construir` → `data/atlas/ciudades*.json`.
- Índice del Atlas por ciudades y una página por ciudad (`atlas-literario/<ciudad>/`), cada relación con su fuente.
- n20 se paró sin commit; su árbol se confirmó en `21c2695a7cb` y se abrió la PR #3270.

## Correcciones n22 (27/12)
Commits: `9e6458a1ff6` (datos y forma), `8d41cfe75fc` (libros retirados), más la unión de `origin/main`.

| # | Antes (n20, 01:25) | Después (n22) |
|---|---|---|
| 1 Ciudades españolas | Tipo Q2074737 (municipio de España) no colgaba de Q486972: Sevilla, Oviedo, Santiago… marcadas «asentamiento: false». | Asentamiento por clase: también municipio (subclase de Q15284) que no sea país ni región. `tests/test_atlas_ciudades_clases.py` (Sevilla Q2074737 sí, Barcelona Q515 sí, país no). Entran Valencia, Zaragoza, Vigo, Salamanca, Valladolid, Granada, Bilbao, Oviedo, San Sebastián, León, Pamplona, Santiago, Córdoba, Cartagena, Toledo, Santander. Monterrey no llega ni al umbral de datos. |
| 2 Barrios | Hampstead como ciudad aparte; dos «Tokio». | Hampstead dentro de Londres; Manhattan/Brooklyn/Queens van a Nueva York; una sola Tokio. |
| 3 Lugares repetidos | 46 repetidos (Barcelona: 4× La Rambla, 3× «Templo Expiatorio de la Sagrada Familia»). | 0. Un lugar = una entrada con sus libros y autores; nombre común («Sagrada Familia: 3 libros»). |
| 4 Orden de autores | Por recuento de libros antiguos: Barcelona empezaba por César Mallorquí, Artur Laperla, Albert Espinosa. | Por demanda (ventas y títulos en Amazon): Vargas Llosa, Ruiz Zafón, Mendoza, Falcones, Matute, Marsé… Zafón y Mendoza no salían porque solo contaba libros antiguos. |
| 5 Títulos | «La Sombra del Viento: 1 (Carlos Ruiz Zafón)», dos ediciones de la misma obra. | `display_title`: «La sombra del viento», «Marina», una edición por obra. |
| 6 Homónimas | «Cambridge», «Portland» sin distinguir. | Cambridge (Reino Unido) / Cambridge (Estados Unidos), Portland (Oregón) / Portland (Maine). |
| 7 Mínimo útil | 112 ciudades con página, algunas con 3 autores y sin libros (Forlì, Peoria, Torrelavega, Tucson). | Página solo con 5 autores y 5 libros, o 5 autores y 4 lugares: **22 de 148** con página (Madrid, Barcelona, Nueva York, Londres, París, Ciudad de México, Buenos Aires, Sevilla, Roma, Tokio, Boston, Berlín, Viena, San Francisco, Nápoles, Dublín, Estocolmo, Oxford, Bruselas, Edimburgo, Praga, Lisboa). Las otras 126 guardan sus datos en `ciudades.json` (`publicada: false`). Nació / vivió / murió / ambientado se distinguen en cada autor y libro. |
| 8 Desborde | Captura de Madrid 13.088 px de ancho; Barcelona 6.368. | `scrollWidth` = ancho de ventana a 390 y 1366 en Barcelona, Sevilla e índice (medido hoy). `tests/test_atlas_desborde.py` lo vigila (índice, Madrid, Barcelona, Sevilla). |
| 9 Ficha de ciudad | Texto largo de dos pantallas con hueco a la izquierda. | Estructura de #3268: abanico de 3 portadas, nombre y recuentos con párrafo concreto, «Empieza por este libro» con Amazon; pestañas Libros, Autores, Lugares, La ciudad, Preguntas. Sant Jordi, Qué sabemos, Antes de ir y Fuentes, plegados en «La ciudad». |
| 10 H1 y título | «Barcelona: Ciudad de la Literatura y Sant Jordi». | «Barcelona en los libros: novelas, autores y lugares». |
| 11 Lugares | Lista de líneas con «Fuente». | Tarjetas con portadas pequeñas y enlaces; fuentes en un desplegable al final. |
| 12 Fuentes | «Fuente»/«Wikidata» en cada autor y libro. | Un desplegable «De dónde salen estos datos» por sección. |
| 13 Índice | Media pantalla vacía; tarjeta gris con línea dorada; Nueva York con «Un hombre de honor» dos veces. | Cabecera compacta como el catálogo; tarjeta blanca; tres portadas distintas; autores nombrados por demanda. |

Arreglo extra (27/12, esta sesión): `build-atlas-pages.py` ya no enlaza libros que han dejado de estar en la web (Madrid enlazaba un sudoku retirado y el contrato de publicación fallaba con «libro sin HTML»).

## Verificaciones
- `build-atlas-pages.py --check`: PASS (22 ciudades, 18 fichas y hub, al día tras unir main).
- `check_atlas_release_contract.py`: 0 errores.
- Contratos de la puerta, fichero a fichero: atlas_ciudades_clases, atlas_desborde, atlas_directory_allowed, atlas_independiente, atlas_place_authors, check_js_lint_qa, check_reading_data_cobertura, css_has_raiz, gh_listas, git_rutas_nul, gpt_modo, reparar_en_origen, reparto_workers, salida_qa_js, un_solo_azul, atlas-wikidata-feed: verdes.
- Las 35 páginas de `atlas-literario/` tienen exactamente un H1.
- Capturas (Playwright, portadas servidas desde el almacén como en producción): `C:/GIT/web-escritor/.ci/capturas-atlas/{barcelona,sevilla,indice}-{movil,escritorio}[-completa].png`.

## Fallos y avisos
- `test-atlas-pages.py::test_atlas_is_in_registry_navigation_and_public_namespace`: necesita `sitemap.xml`, que es generado y no está en git (falla igual en cualquier worktree). Lo cubre Actions.
- `puerta_previa.py` en Git Bash mata el shell sin salida: es lo que dejó parada la sesión anterior. Causa: `test-publish-qa-refresh.py` lanza `materializar_generados.py --asegurar` (el catálogo entero; prohibido en local). `test_carga_escribe_solo_lo_publicable.py` y `test_titulos_un_solo_h1.py` (recorre todo el árbol publicado) se colgaron en local: delegados a Actions. Merece fila en `.ci/pendientes/actions/`: la puerta debería excluir los contratos que materializan el catálogo.
- En local las portadas no se ven (`/assets/reading-covers/…` se reescribe al almacén en `build-public-dist.py`); en producción sí.

## Pendiente
- Revisión de David de la PR #3270 (sigue sin fusionar).
- Que Actions confirme los contratos delegados.
