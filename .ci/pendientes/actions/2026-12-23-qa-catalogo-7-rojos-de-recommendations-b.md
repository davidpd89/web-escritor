---
estado: "[ ]"
prioridad: "normal"
tarea: "QA catálogo: 7 rojos de recommendations-browser-qa que no son de la regla del filtro (23/12)"
pr: "#2781"
---
QA catálogo: 7 pasos de recommendations-browser-qa siguen rojos en main tras #2781 y no son de la regla del filtro (línea base: run 51345059831, 23/12).
  - Medido: guia-web (faltan pasos «Cambia de vista», «Este género», inicio); reading-catalogue-browser (html{font-size:200%} a 320 px); reading-intake-browser («Author page lists its books» / sello 0 !== 52, tras #2745); reading-commerce-browser («Anna Karénina · Newton Compton Editores» no es prefijo de «Anna Karénina (VINTAGE)»); catalogue-mobile-discovery (false !== true); reading-type-selector-browser (espera «Novela» primera en el grupo viejo, ahora oculto y alfabético: la fila visible es «Tipo de libro» = grande, #2728); catalogue-user-profiles (usa las casillas grupo/genero, ahora data-facet-offstage hidden; scrollIntoView agota 30 s).
  - Arreglo permanente: cada uno decidir con los datos si es fallo de la web (ficha de autor/sello y título son candidatos) o QA viejo del rediseño D6 (#2728); los QA, con qa/lib/reglas-catalogo.mjs y las facetas reales de la página, nunca listas fijas.
  - Método: un PR que cambie la UI del catálogo despacha recommendations-browser-qa.yml sobre su rama antes de fusionar (desde #2754 no corre en PR).
