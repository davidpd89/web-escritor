# Validación del JSON-LD en producción (23/12/2026)

Rama `feat/jsonld-validacion`. Tarea: validar el JSON-LD real de https://davidportodiaz.com y arreglar en el generador.

## Qué se validó (producción, 23/12)

`scripts/auditar_jsonld_produccion.py` (nuevo) sobre el sitemap:
- Muestra principal: 150 páginas (45 fichas de libro, 25 autores, 15 editoriales, 12 géneros, 15 herramientas,
  5 listados, 33 fijas) y 2.232 URL propias de `@id`/`url`/`item` con HEAD. **Todas 200.**
- Ampliaciones: 336 páginas más (219 fijas: atlas, cuaderno, eventos...) y 779 más con cuotas ×8 sin HEAD.
  En total, ~1.260 páginas.
- No hay páginas de saga propias en el sitemap: las sagas están en las fichas (`#orden-saga`).

Comprobaciones (`scripts/jsonld_reglas.py`, nuevo y compartido con el contrato): JSON válido y contexto schema.org;
tipos, propiedades y enumeraciones del vocabulario oficial (copia compacta en `data/schemaorg-vocab.json`, generada con
`scripts/schemaorg_vocab.py --actualizar` desde schemaorg-current-https.jsonld: 939 tipos, 1.538 propiedades) con dominio
heredado; mínimos de Google para Book, BreadcrumbList, FAQPage, Person/Organization, ItemList y Offer; sin valoraciones;
duplicados (BreadcrumbList repetida, bloques iguales, mismo `@id` con datos distintos); paridad del Book de la ficha
(el que tiene `url` = la página) con el HTML visible: h1, autor, ISBN, precio y año.

## Errores encontrados (agrupados) y arreglo

| Clase | Alcance | Generador | Arreglo |
|---|---|---|---|
| `book-sin-author` | todos los listados `#catalogo` (`/recomendaciones/`, `/pagina/N/`, kindle, audiolibros): 48 Book sin autor por página | `build-reading-catalogue.py` (ItemList del catálogo) | se añade `author` (Person con nombre) si el libro tiene autores |
| `itemlist-sin-url-ni-item` | fichas con saga: los otros libros de la saga eran ListItem solo con `name` | `build-reading-catalogue.py` (`#orden-saga`) | `item: {"@type":"Book","name":...}` |
| `itemlist-sin-url-ni-item` | 3 rutas del Atlas: paradas solo con `name` | `build-atlas-pages.py` (`#stops`) | `item: Place` con `url` de su ficha si existe; 3 páginas regeneradas |

Sin errores: vocabulario (0 tipos o propiedades inexistentes), BreadcrumbList, FAQPage, Offer, duplicados, paridad con
el HTML visible y URL de `@id`/`url`.

Falsos positivos descartados al ajustar las reglas: autor por referencia `@id`; ediciones en `workExample` (heredan
título y autor de la obra); menciones (`@type`/`@id`/`name`/`url`); antología con `contributor` («Al otro lado»); Book
de la portada sin `url` propia (no es la entidad principal); anotaciones `query-input`.

## Contrato

Se amplía `tests/test-published-jsonld-integrity.py` (no se crea otro): sobre cada página del sitemap generada aplica
`jsonld_reglas.errores_pagina` + `paridad` y falla con un resumen por clase; clase `Reglas` con un caso por regla.

## Verificaciones

- Reglas sobre ~1.260 páginas de producción: solo quedan las 3 clases de arriba (corregidas en el generador; producción
  cambia al desplegar).
- `pytest`: clases `Reglas` y `PersonasConFuente` en verde (9), `test_book_saga_jsonld.py` y las 4 de la norma en verde.
- `build-atlas-pages.py --check`: PASS tras regenerar.
- `test_jsonld_on_published_pages`, `test-atlas-pages` (1 caso) y `test-security-csp-inline-hashes` no se pueden correr
  en local (no hay `sitemap.xml`/árbol generado): los cubre Actions. `puerta_previa` lista 192 contratos: la cubre Actions.

## Pendiente

- Veredicto de la CI de la PR (no esperado, norma). Último run completado de «Contratos en main tras fusionar» en main:
  failure (anterior a esta PR).
- Tras desplegar: `python scripts/auditar_jsonld_produccion.py --dir <tmp>` debe salir sin errores.
- Si el contrato detecta en el sitio completo una clase no vista en la muestra, arreglar en el generador (no eximir).
