# Check content indexes rojo en main (27/12/2026)

Rama: `fix/atlas-enlaces-autopublicados`. Runs rojos: 52152103244 (c750cfb07, carga #3331) y 52152270416 (dba9a4d82).
Último verde: 52147452036 (0d8a16568).

## Causas (dos, en los tres grupos de la matriz)

1. **paginas + catalogo**: la carga #3331 aplicó el detector de #3327 (Editorial Letra Minúscula = autopublicado) y
   esas fichas dejaron de estar en la web. `atlas-literario/*.html` (versionado) seguía enlazando 8 libros y 3 autores
   (Chesterton, José María Valverde Pacheco, Guillermo Llorente) → 25 `[broken]` y `--check` «salida desactualizada».
   `load_cities` ya filtraba libros retirados, no autores.
2. **general**: #3321 subió `reading-catalogue.css/js` a `?v=119/112` en `scripts/templates/reading-catalogue.html.tmpl`
   y `scripts/build-radar-opportunities.py` sin tocar `TRACKED_ASSETS` (118/111) → 128.346 avisos en
   `check-asset-versions.py`. Por ADR 0006 la `?v=` del repo no se sube (el dist pone la huella).

## Cambios

- `scripts/build-atlas-pages.py`: `load_cities` deja solo los autores (ciudad y lugares) con algún libro en la web
  (misma regla que `active_authors` del catálogo). El recuento sigue siendo el de `ciudades.json`: tomarlo del
  catálogo vivo dejaría el HTML desfasado en cada carga.
- 10 páginas del Atlas regeneradas (`build-atlas-pages.py ... --check` → PASS; 0 enlaces a los 11 destinos rotos).
- `?v=` de reading-catalogue vuelven a 118/111 (plantilla, radar y `convocatorias-escritores/index.html`).
- Contratos: `test_atlas_remate_n23.py` (autor sin libros en la web no se enlaza);
  `test_builders_versiones_vigentes.py` ahora mira también `scripts/templates/*.tmpl` (comprobado: con la plantilla de
  main falla).

## Verificado en local

- Contratos del Atlas, de versiones y los de «antes de cada push»: verdes.
- `test_rutas_publicas`, `test-v1-core-stylesheet-contract`, `test_check_asset_versions_raiz` y
  `check-asset-versions.py` piden las páginas generadas: los cubre Actions.
- `puerta_previa.py` se cortó a 590 s sin salida; corrí a mano sus 24 contratos elegidos.

## Pendiente

- Ver en verde `content-index-check.yml` despachado sobre la rama (URL en la salida del trabajador).
- Ajeno a esta tarea, rojo en «Contratos en main»: tope de selectores `:has()` con sujeto html/body (10 > 9),
  probablemente CSS de #3321.
- Clase: la carga no regenera `atlas-literario/` tras retirar libros; hoy lo tapa el filtro en `load_cities`, pero el
  HTML versionado queda viejo hasta que alguien lo regenere (fila en `.ci/pendientes/actions/`).
