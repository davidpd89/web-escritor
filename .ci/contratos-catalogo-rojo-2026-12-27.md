# Contratos del catálogo rojo en main (27/12/2026)

Aviso del vigilante (27/12 20:45): `contratos-catalogo.yml` con 2 failure seguidas en main.

- Último verde: 53ce82b7c (run 52128765131, 15:16 UTC).
- Primer rojo: 2e1bec0fb (run 52152157880); siguientes rojos: a5afcf319 (52157080446) y 773777015 (52162024255).

## Causa (por fallo)

1. `test_reading_catalogue_navigation_ux…test_only_reliable_filters_and_no_scores_are_public` (`None` en
   data-categories): #3321 (2e1bec0fb) añadió los filtros `con-adaptacion`, `en-prime-video`, `con-banda-sonora` y
   `embarazo-y-bebes` (`extras_amazon.GRUPOS`) sin sumarlos a `propias` del contrato. **Ya arreglado en origen** por
   #3337 (75f7c0725), que añade `extras_amazon.GRUPOS` a `propias`.
2. `test_reading_author_split…test_retired_profiles_point_to_existing_heirs` y
   `…test_published_catalogue_has_one_person_per_author` (7 libros: Marcus Aurelius, Hojeda, Dante, Brontó…): datos
   de la carga #3331 (c750cfb07) con bajas/registro de autores desfasados. **Ya arreglado** por los artefactos
   regenerados #3335 (1a3f3f235), que reescriben `data/reading-author-retirements.json` y `data/reading-authors.json`.

## Verificado

- En local sobre 75f7c0725: `test_published_catalogue_has_one_person_per_author` pasa; en
  `test_retired_profiles_point_to_existing_heirs` pasan las comprobaciones de slugs (el único fallo local es la
  falta de `index.html` generados en el worktree parcial; en Actions se materializan).
- En el hub publicado (`/recomendaciones/indice-catalogo.json`) todos los valores de data-categories sin tipo están
  en `propias` del contrato vigente.
- Este PR no cambia código: solo este informe y la fila de pendientes. El veredicto real es el run del workflow
  despachado sobre la rama (ver PR).

## Pendiente

- Arreglo permanente (fila en `.ci/pendientes/actions/`): que un valor nuevo de filtro se declare en un único sitio
  que lea el contrato, para que una PR de filtros no deje main rojo 4 h.
- Worktree creado por `wt.py nuevo` salió con el índice vacío (65 971 «D» en stage); se reparó con `git reset -q`.
  Si se repite, revisar `wt.py nuevo` con git lento.
