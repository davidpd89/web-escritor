# Categorías de Amazon: D8 (qué llevan los libros) y D9 (consumidores) — 23/12/2026

Rama `fix/categorias-amazon-consumidores`, desde origin/main 77ab2d7a1eb. #2689 (datos) y #2702 (ficha completa) siguen ABIERTAS.

## Qué campo es cada cosa
- **Categorías propias** (géneros/temáticas/edad/época/temporada/contenido): `categorias` en `meta.json` (37 géneros, 43 temáticas,
  9 edad, 8 temporada, 4 época, 2 contenido; ninguna inactiva) y la relación `libro_categorias` (`libro-categorias.json`).
  Es lo que leen la web, Telegram, Discord, Pinterest y RRSS.
- **Categorías de Amazon**: `categorias_amazon` en cada libro (rutas de departamento, «Infantil > Fantasía»). Diseño actual:
  son **evidencia**, no sustituyen a las propias. `reading_taxonomy.department_genre` las traduce a un género propio solo en el
  respaldo (`GenreFallback.pick`), y los textos las usan como evidencia. Ninguna de las dos PR cambia la taxonomía.

## D8 (catálogo cargado con `reading_catalogue_store.load`; hoy = 2026-12-23; presente = últimos 3 meses)
28 274 libros (28 156 publicados, 118 borradores).

| Publicados | futuro | presente | pasado | sin fecha | total |
|---|---|---|---|---|---|
| main: con `categorias_amazon` | 0 | 0 | 0 | 0 | **0** |
| main: solo propias | 2 036 | 10 089 | 16 007 | 24 | 28 156 |
| con #2689: Amazon + propias | 436 | 41 | 40 | 2 | **519** |
| con #2689: solo propias | 1 600 | 10 048 | 15 967 | 22 | 27 637 |

- Ningún publicado sin género propio. Borradores: 90 solo propias, 28 sin ninguna (7 futuros, 20 presente, 1 pasado).
- Conclusión: los libros NO tienen «las categorías nuevas en lugar de las antiguas»; llevan las propias y, cuando #2689 se
  fusione, 519 sumarán `categorias_amazon` como evidencia (sobre todo novedades futuras). Si David quería sustituir la
  taxonomía propia por la de Amazon, eso no está hecho en ninguna PR: es una decisión de arquitectura aparte.

## D9 (consumidores revisados con datos reales, main y rama de #2689: mismas cifras)
- `scripts/reading_telegram.py` + `reading_telegram_worker.py` (19 canales temáticos de `data/communities.json`): todos con
  libros (terror 512 el menor, infantil-juvenil 5 168 el mayor) y con futuros (poesía 46 el menor). Ninguna categoría inexistente.
- `scripts/build-reading-catalogue.py` (bloque de canal por género) y `build-community-page.py`: leen el mismo
  `communities.json`; `tests/test_genre_channel.py` ya exige que cada canal sea alcanzable.
- `scripts/build-reading-pinterest-rss.py` / `export-reading-pinterest-plan.py` (`data/reading-pinterest-boards.json`, feeds
  APAGADOS `rss_enabled=false`): **roto** el tablero cocina-y-alimentacion, que nombraba `tema-nutricion-belleza-y-fitness`
  (ya no existe; hoy `nutricion-y-bienestar`). **Vacío** portales-mundos-magicos (`portales`, `mundos-paralelos`: existen pero
  ningún libro las lleva). Anterior a Amazon; no publica nada mientras siga apagado.
- RRSS_DavidPorto (solo lectura): `SISTEMA_DIARIO_PINTEREST/plan/prototipos/catalogo_web.py` + `generos.py` (novedad del día
  Pinterest): leen `libro_categorias`; en `GENEROS` sobran 4 temporadas que el catálogo no tiene (`dia-de-la-madre`,
  `dia-del-padre`, `san-valentin`, `verano`) y 3 ids sin libros (`fantasia-juvenil`, `fantasia-oscura`,
  `tema-diccionarios-y-referencia`): solo colores de etiqueta, no rompe. `tools/pinterest_book_covers.py`: sus 9 tableros
  tienen libros (742-10 832), pero sigue leyendo el JSON único `data/reading-catalogue.json`, que no existe desde #1702
  (sistema pausado; ya anotado en RRSS `.ci/2026-12-05-pinterest-catalogo-troceado.md`). `SISTEMA_PROMO_COMUNIDAD/medir_audiencia.py`
  solo lee canales, no categorías.

## Cambios de esta PR
- `data/reading-pinterest-boards.json`: `tema-nutricion-belleza-y-fitness` → `nutricion-y-bienestar`.
- `tests/test_contrato_telegram.py`: `test_ningun_canal_tematico_se_queda_sin_libros` — con el reparto real (`home_chat`) sobre
  todo el catálogo, falla si un canal temático de Telegram se queda con cero libros (el contrato ya exigía que sus categorías existieran).
- `tests/test_reading_pinterest_rss.py`: `BoardsAgainstCatalogueTest` — categorías de tableros existentes en el catálogo (fallaba
  antes del arreglo) y, cuando se encienda el feed, ningún tablero sin libros.

## Verificado
- `tests/test_contrato_telegram.py` 4/4, `tests/test_reading_pinterest_rss.py` 11 + 1 saltado; puerta mínima de la norma 54/54; `puerta_previa.py` 47 contratos en verde (`test_materializar_del_dia.py` sin terminar en 300 s: lo cubre Actions).

## Pendiente
- Pinterest RSS, antes de encender: tablero portales-mundos-magicos vacío (decidir categorías o quitarlo; el contrato lo
  pedirá) y `pilot_book_id` apunta a Coraline (`isbn-9788418637032`), borrada en #2579.
- RRSS: `tools/pinterest_book_covers.py` debería usar `catalogo_web.cargar` si se reactiva; limpiar ids sobrantes de `generos.py` (opcional).
- Sustituir la taxonomía propia por la de Amazon, si es lo que se busca: no está planteado en ninguna PR.
