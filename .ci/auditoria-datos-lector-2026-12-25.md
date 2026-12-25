# Auditoría de datos publicados (25/12/2026)

Script: `python scripts/auditar_datos_lector.py` (solo lectura; recuento + 5 ejemplos por clase). Base: 29.768 fichas publicadas de `data/reading-catalogue/libros`, más `libro-categorias.json` y `assets/reading-market.json`.

## Recuentos (heurística del script; algunas clases tienen falsos positivos, ver notas)
| Clase | Casos | Veredicto |
|---|---|---|
| autor = editorial (regex «Ediciones/Editorial/Books/Press/SL…») | ~330 reales (+449 autor propio = editorial, legítimo; +72 KDP) | pendiente: «Susaeta Ediciones» como autor es firma corporativa real; decidir criterio |
| páginas 0-10 o >3000 | 235 | **1-2 páginas: 28 fichas, ARREGLADO**. 10 u 8 págs (162) son libros de cartón: reales. >3000 (21): mezcla de packs reales (Enterría 7000) y errores (La pelirroja de Auschwitz 4000), sin regla mecánica segura → pendiente |
| autor en mayúsculas | 197 (142 firmas) | pendiente, gusto: BALLON, CLAMP, KEKO son seudónimos reales; IAEA, siglas |
| título con código/tienda | 72 («(Nuevo pvp)» 59, «(Nuevo isbn)» 2, « - ISBN» 11) | **ARREGLADO** (regla `etiqueta_de_tienda`). «Amazonía», «PVP» en medio no cuentan |
| infantil con género adulto | 50 | pendiente, gusto: Biblias infantiles (religión) y terror infantil son plausibles |
| rebaja sin precio anterior | 31 | pendiente: precio < PVP sin referencia; puede ser descuento real de Amazon sin «antes» |
| kindle > tapa dura | 20 | pendiente: casi todos Tubolsillo 9,49 vs 9,45 (real); varios con «tapa dura» mal etiquetada |
| saga con 2 libros mismo número | 18 | pendiente: ediciones especiales del mismo tomo (hay que agrupar, no borrar) |
| precio 0 o >300 € | 13 | pendiente: libros jurídicos/obras completas caros (reales); revisar «Animales fantásticos ilustrado» 311 € |
| fecha <1950 o >18 meses | 1 | `La litosfera del duelo` 1926-10-01, <10 casos; no se toca |
| mismo libro dos veces | 1 | <10 |
| idioma no español, editorial vacía, SL repetido, sin autor, portada repetida, valoración sin votos | 0 | limpio |

## Arreglado en origen (para toda su clase)
- `scripts/reading_titles.py`: `etiqueta_de_tienda` / `sin_etiqueta_de_tienda`; `scripts/reparar_en_origen.py`: regla `etiqueta_de_tienda`. NO está en el contrato de datos a propósito: con 72 fichas ya publicadas un contrato nuevo pondría main en rojo y pararía la carga que las repara.
- `scripts/reading_normalizar.py`: `normalizar_paginas` (1-2 páginas se retiran con la frase «Consta de N página»), regla `paginas_de_estuche`; `catalogo_amazon.py` ya no deja entrar 1-2 páginas.
- Pruebas: `tests/test_reparar_en_origen.py` (`EtiquetaDeTienda`, `PaginasDeEstuche`).

## Comprobado
- pytest de la puerta (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 39+ OK. `puerta_previa.py`: todo OK salvo `test-reading-static-pagination.py` y `test_book_title_schema_consistency.py`, que necesitan el sitio construido (no existe en local; las cubre Actions). `import-reading-sheet.py --check` OK.
- Web: https://davidportodiaz.com/recomendaciones/libros/tarot-necronomicon-9788445019658/ muestra «1 página»; `.../akira-color-01-nuevo-pvp-1-9788467968248/` muestra «Akira color 01 (Nuevo pvp): 1» en el h1.

## Pendiente
- Que la próxima carga aplique el reparador (los datos publicados siguen igual hasta entonces).
- Clases pendientes de la tabla; las de gusto van a lista aparte.
- Sin construir el catálogo local; sin procesos temporales abiertos.
