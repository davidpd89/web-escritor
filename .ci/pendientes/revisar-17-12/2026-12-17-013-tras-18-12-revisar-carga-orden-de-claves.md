---
estado: "[x]"
prioridad: "normal"
tarea: "(tras 18/12, revisar-carga) Orden de claves en data/reading-catalogue/libro-categorias.js…"
pr: ""
---
(tras 18/12, revisar-carga) Orden de claves en data/reading-catalogue/libro-categorias.json: 12.097/53.740 relaciones sin ordenar porque unos escritores llaman a store.save(sort_keys=True) (intake, catalogo_amazon, editoriales_desde_libros, backfill) y otros no (reading_quarantine, classification-verdicts, normalize-authors, amazon-audit, import-sheet). Cada PR de datos reordena miles de líneas. Arreglo de origen: forma canónica única en reading_catalogue_store.split/save (siempre ordenado) y quitar el parámetro; un PR de datos de una sola vez.
  - 23/12: verificado en main. reading_catalogue_store.save ya no tiene parámetro y dumps usa siempre sort_keys=True; ningún escritor pasa sort_keys (git grep)
